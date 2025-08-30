# OpenAI API Debug Proxy

A minimal FastAPI proxy for OpenAI-style APIs that logs every request/response and provides a simple UI to browse them. Supports streaming responses (SSE) pass-through.

## Quick start (Docker Compose)

- Copy `.env.sample` to `.env` and edit as needed.
- Run:

```
docker-compose up --build
```

- Open the UI at: http://localhost:8000/ui
- Point your OpenAI client at this proxy and keep paths unchanged: the proxy transparently forwards any `/*` to the upstream (e.g. `/v1/...`, `/openai/v1/...`).

## Features

- Transparent proxy that forwards any path `/*` to `UPSTREAM_BASE_URL/*` (default upstream: `https://api.openai.com`).
- Adds `Authorization: Bearer $OPENAI_API_KEY` if the client didn’t send one.
- Logs requests and responses to `./data/requests/<id>/` as:
  - `record.json` with metadata and parsed JSON previews
  - `request_body.bin` and `response_body.bin` (raw bodies)
- Simple UI:
  - List all requests
  - View details with raw JSON
  - If the request body contains `messages` (Chat Completions format), render a chat-like view of the request
  - Delete all logs from the index page

## Environment variables (.env)

- `UPSTREAM_BASE_URL` – Base URL for upstream API (default `https://api.openai.com`).
- `OPENAI_API_KEY` – Optional default key if clients don’t send `Authorization`.
- `PORT` – Port exposed by the container (default `8000`).
- `DATA_DIR` – Directory inside the container used for logs (default `/app/data`).

## Local development

You can also run locally with uvicorn:

```
pip install -r requirements.txt
export OPENAI_API_KEY=sk-...
uvicorn app.main:app --reload
```

Visit http://localhost:8000/ui

## Notes

- Streaming responses (`text/event-stream`) are forwarded and captured. The UI displays the request chat if present; streamed responses are shown as raw text unless they’re valid JSON.
- This is a minimal tool intended for debugging and inspection. Do not expose it publicly without authentication and rate limiting.
