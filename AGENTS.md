# Repository Guidelines

## Project Structure & Module Organization
- Source: `app/main.py` (FastAPI app, request logging, proxy logic).
- UI: Jinja2 templates in `app/templates/` and assets in `app/static/`.
- Data: request logs under `data/requests/<id>/` (`record.json`, `*_body.bin`).
- Config: `.env` (copy from `.env.sample`), container files `Dockerfile`, `docker-compose.yml`.

## Build, Test, and Development Commands
- Install (local): `pip install -r requirements.txt`.
- Run (dev): `uvicorn app.main:app --reload` then open `http://localhost:8000/ui`.
- Run (Docker): `docker-compose up --build` (UI at `http://localhost:4001/ui`).
- Health check: `curl http://localhost:8000/healthz` (or `:4001` when using Compose).
- Upstream probe: on startup we best‑effort call `/openai/v1/models` to verify reachability.

## Coding Style & Naming Conventions
- Python 3.11, 4‑space indentation, follow PEP 8 and use type hints.
- Names: `snake_case` for functions/vars, `PascalCase` for classes.
- FastAPI: keep the catch‑all proxy route last; avoid heavy logic in route handlers—prefer small helpers.
- Templates: keep logic minimal; reuse Jinja filters in `main.py` (`datetime`, `tojson`).

## Testing Guidelines
- No formal test suite yet. When adding logic, write pure, unit‑testable helpers.
- Manual checks: 
  - `curl -H "Authorization: Bearer $OPENAI_API_KEY" http://localhost:4001/openai/v1/models`
  - Send a streamed request and confirm UI shows the record and raw stream.
- If adding tests, prefer `pytest` + `httpx.AsyncClient` and place them under `tests/` (e.g., `tests/test_proxy.py`).

## Commit & Pull Request Guidelines
- Commits: imperative mood, present tense; concise subject (≤72 chars) + focused diffs. Scope tags welcomed (e.g., `proxy:`, `ui:`, `storage:`).
- PRs: clear description, motivation, screenshots for UI changes, repro steps, linked issues, and any `.env`/config updates.

## Security & Configuration Tips
- Do not commit secrets. `.env` is git‑ignored—keep real keys local.
- Key vars: `UPSTREAM_BASE_URL`, `OPENAI_API_KEY`, `PORT`, `DATA_DIR`.
- Persist logs with the Compose volume `./data:/app/data`; clear via UI “Clear” or remove `data/requests/`.

