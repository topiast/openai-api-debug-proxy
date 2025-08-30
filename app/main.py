import asyncio
import base64
import json
import os
import pathlib
import time
import uuid
from typing import Dict, Any, Optional, AsyncIterator
import shutil

import httpx
from fastapi import FastAPI, Request, Response, Depends
from fastapi.responses import RedirectResponse, HTMLResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from dotenv import load_dotenv


load_dotenv()


DATA_DIR = pathlib.Path(os.getenv("DATA_DIR", "/app/data")).resolve()
DATA_DIR.mkdir(parents=True, exist_ok=True)

UPSTREAM_BASE_URL = os.getenv("UPSTREAM_BASE_URL", "https://api.openai.com").rstrip("/")
DEFAULT_API_KEY = os.getenv("OPENAI_API_KEY")

PORT = int(os.getenv("PORT", "8000"))


app = FastAPI(title="OpenAI API Debug Proxy")

static_dir = pathlib.Path(__file__).parent / "static"
templates = Jinja2Templates(directory=str(pathlib.Path(__file__).parent / "templates"))
# Template filters
def _filter_datetime(ts: int) -> str:
    try:
        return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(int(ts)))
    except Exception:
        return str(ts)

def _filter_tojson(v: Any, indent: Optional[int] = None) -> str:
    try:
        return json.dumps(v, ensure_ascii=False, indent=indent)
    except Exception:
        return str(v)

templates.env.filters["datetime"] = _filter_datetime
templates.env.filters["tojson"] = _filter_tojson
app.mount("/static", StaticFiles(directory=str(static_dir)), name="static")


class RequestStore:
    def __init__(self, base_dir: pathlib.Path):
        self.base_dir = base_dir
        self.requests_dir = self.base_dir / "requests"
        self.requests_dir.mkdir(parents=True, exist_ok=True)
        self._lock = asyncio.Lock()

    def _new_id(self) -> str:
        # Time-based UUID for readability + ordering
        return f"{int(time.time()*1000)}-{uuid.uuid4().hex[:8]}"

    async def save_record(
        self,
        *,
        method: str,
        path: str,
        query: str,
        request_headers: Dict[str, Any],
        request_body: bytes,
        response_status: int,
        response_headers: Dict[str, Any],
        response_body: bytes,
    ) -> str:
        rid = self._new_id()
        rdir = self.requests_dir / rid
        rdir.mkdir(parents=True, exist_ok=True)

        req_json: Optional[Any] = None
        req_text: Optional[str] = None
        if request_body:
            try:
                req_json = json.loads(request_body)
            except Exception:
                try:
                    req_text = request_body.decode("utf-8", errors="replace")
                except Exception:
                    req_text = None

        resp_json: Optional[Any] = None
        resp_text: Optional[str] = None
        if response_body:
            try:
                resp_json = json.loads(response_body)
            except Exception:
                # Only attempt text decode for small-ish payloads
                if len(response_body) < 2_000_000:
                    try:
                        resp_text = response_body.decode("utf-8", errors="replace")
                    except Exception:
                        resp_text = None

        record: Dict[str, Any] = {
            "id": rid,
            "created_at": int(time.time()),
            "method": method,
            "path": path,
            "query": query,
            "request_headers": request_headers,
            "response_status": response_status,
            "response_headers": response_headers,
            # Pointers to raw bodies
            "request_body_file": "request_body.bin" if request_body else None,
            "response_body_file": "response_body.bin" if response_body else None,
            # Parsed helpers
            "request_body_json": req_json,
            "request_body_text": req_text,
            "response_body_json": resp_json,
            "response_body_text": resp_text,
        }

        # Write files atomically within lock
        async with self._lock:
            (rdir / "record.json").write_text(json.dumps(record, ensure_ascii=False, indent=2))
            if request_body:
                (rdir / "request_body.bin").write_bytes(request_body)
            if response_body:
                (rdir / "response_body.bin").write_bytes(response_body)

        return rid

    def list_records(self, limit: int = 200):
        items = []
        for child in self.requests_dir.iterdir():
            if not child.is_dir():
                continue
            rec_file = child / "record.json"
            if rec_file.exists():
                try:
                    data = json.loads(rec_file.read_text())
                    items.append(data)
                except Exception:
                    continue
        items.sort(key=lambda d: d.get("created_at", 0), reverse=True)
        return items[:limit]

    def get_record(self, rid: str) -> Optional[Dict[str, Any]]:
        rec_file = self.requests_dir / rid / "record.json"
        if rec_file.exists():
            try:
                return json.loads(rec_file.read_text())
            except Exception:
                return None
        return None


store = RequestStore(DATA_DIR)


def build_upstream_url_direct(path: str, query: str) -> str:
    # Proxy exactly the incoming path to the upstream
    # Ensure we don't end up with double slashes
    path = "/" + path.lstrip("/") if path else ""
    url = f"{UPSTREAM_BASE_URL}{path}"
    if query:
        url += f"?{query}"
    return url


def prepare_upstream_headers(incoming: Dict[str, str]) -> Dict[str, str]:
    headers: Dict[str, str] = {}
    for k, v in incoming.items():
        lk = k.lower()
        if lk in {"host", "content-length"}:
            continue
        headers[k] = v
    # Add default Authorization if missing
    if DEFAULT_API_KEY and not any(h.lower() == "authorization" for h in headers):
        headers["Authorization"] = f"Bearer {DEFAULT_API_KEY}"
    return headers


@app.get("/", response_class=HTMLResponse)
async def root():
    return RedirectResponse(url="/ui")


@app.get("/ui", response_class=HTMLResponse)
async def ui_index(request: Request):
    records = store.list_records(limit=500)
    return templates.TemplateResponse(
        "index.html",
        {"request": request, "records": records},
    )


@app.get("/ui/requests/{rid}", response_class=HTMLResponse)
async def ui_request_detail(rid: str, request: Request):
    record = store.get_record(rid)
    if not record:
        return HTMLResponse(status_code=404, content="Not found")
    # Friendly flags for template
    req_json = record.get("request_body_json")
    has_messages = isinstance(req_json, dict) and isinstance(req_json.get("messages"), list)
    return templates.TemplateResponse(
        "detail.html",
        {"request": request, "record": record, "has_messages": has_messages},
    )


@app.post("/ui/clear")
async def ui_clear_logs():
    try:
        if store.requests_dir.exists():
            for child in store.requests_dir.iterdir():
                try:
                    if child.is_dir():
                        shutil.rmtree(child)
                    else:
                        child.unlink(missing_ok=True)
                except Exception:
                    # best effort; continue
                    continue
    except Exception:
        pass
    return RedirectResponse(url="/ui", status_code=303)


async def stream_proxy(
    upstream_resp: httpx.Response,
) -> AsyncIterator[bytes]:
    async for chunk in upstream_resp.aiter_raw():
        if chunk:
            yield chunk


# Catch-all proxy for any other paths (keep UI/static/health above)
@app.api_route("/{full_path:path}", methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"])
async def proxy(full_path: str, request: Request):
    method = request.method
    query = request.url.query
    path = request.url.path
    url = build_upstream_url_direct(path, query)
    req_body = await request.body()
    upstream_headers = prepare_upstream_headers(dict(request.headers))

    # Use a dedicated client for each request to simplify
    async with httpx.AsyncClient(timeout=None) as client:
        # Stream to support event streams; accumulate for logging
        captured_chunks: list[bytes] = []

        async with client.stream(method, url, headers=upstream_headers, content=req_body) as upstream_resp:
            # Prepare downstream response headers (filter unsafe ones)
            excluded = {"content-encoding", "transfer-encoding", "content-length", "connection"}
            headers = [(k, v) for k, v in upstream_resp.headers.items() if k.lower() not in excluded]

            content_type = upstream_resp.headers.get("content-type", "").lower()
            is_event_stream = "text/event-stream" in content_type

            if is_event_stream:
                async def generator() -> AsyncIterator[bytes]:
                    try:
                        async for chunk in upstream_resp.aiter_raw():
                            if chunk:
                                captured_chunks.append(chunk)
                                yield chunk
                    except httpx.StreamClosed:
                        # Upstream closed the stream; stop cleanly
                        pass
                    finally:
                        # Persist record after stream completes or is closed
                        try:
                            resp_body = b"".join(captured_chunks)
                            await store.save_record(
                                method=method,
                                path=path,
                                query=query,
                                request_headers=dict(request.headers),
                                request_body=req_body,
                                response_status=upstream_resp.status_code,
                                response_headers=dict(upstream_resp.headers),
                                response_body=resp_body,
                            )
                        except Exception:
                            # Best-effort logging
                            pass

                return StreamingResponse(generator(), status_code=upstream_resp.status_code, headers=dict(headers))
            else:
                # Non-streaming response: read fully then return a normal Response
                body = await upstream_resp.aread()
                try:
                    await store.save_record(
                        method=method,
                        path=path,
                        query=query,
                        request_headers=dict(request.headers),
                        request_body=req_body,
                        response_status=upstream_resp.status_code,
                        response_headers=dict(upstream_resp.headers),
                        response_body=body,
                    )
                except Exception:
                    pass
                return Response(content=body, status_code=upstream_resp.status_code, headers=dict(headers))


# Basic health
@app.get("/healthz")
async def healthz():
    return {"ok": True}


@app.on_event("startup")
async def check_upstream_connection():
    """
    On startup, make a test request to the upstream /v1/models to ensure
    the proxy can reach the configured UPSTREAM_BASE_URL and that the
    default API key (if set) is accepted.
    This is best-effort and will only log warnings on failure.
    """
    import logging

    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            # Probe the upstream path expected by your environment
            url = f"{UPSTREAM_BASE_URL}/openai/v1/models"
            # prepare_upstream_headers will add DEFAULT_API_KEY if available
            headers = prepare_upstream_headers({})
            resp = await client.get(url, headers=headers)
            if resp.status_code == 200:
                try:
                    data = resp.json()
                    num_models = len(data.get("data", [])) if isinstance(data, dict) and "data" in data else "unknown"
                except Exception:
                    num_models = "unknown"
                logging.getLogger("uvicorn").info(f"Upstream check: /openai/v1/models reachable, models count: {num_models}")
            else:
                logging.getLogger("uvicorn").warning(
                    f"Upstream check: /openai/v1/models returned status {resp.status_code}"
                )
    except Exception as e:
        logging.getLogger("uvicorn").warning(f"Upstream check failed: {e}")


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("app.main:app", host="0.0.0.0", port=PORT, reload=True)
