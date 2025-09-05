# OpenAI API Debug Proxy

A minimal FastAPI proxy for OpenAI-style APIs that logs every request/response and provides a simple UI to browse them. Supports streaming responses (SSE) pass-through.

## Quick start (Docker Compose)

- Copy `.env.sample` to `.env` and edit as needed.
- Run:

```
docker-compose up --build
```

- Open the UI at: http://localhost:4001/ui (Docker Compose maps port 8000 to 4001)
- Point your OpenAI client at this proxy and keep paths unchanged: the proxy transparently forwards any `/*` to the upstream (e.g. `/v1/...`, `/openai/v1/...`).

## Features

- **Transparent proxy** that forwards any path `/*` to `UPSTREAM_BASE_URL/*` (default upstream: `https://api.openai.com`).
- **Auto-authentication**: Adds `Authorization: Bearer $OPENAI_API_KEY` if the client didn't send one.
- **Request logging**: Saves all requests and responses to `./data/requests/<id>/` as:
  - `record.json` with metadata and parsed JSON previews
  - `request_body.bin` and `response_body.bin` (raw bodies)
- **Streaming support**: Properly handles and logs `text/event-stream` responses (SSE).
- **Simple web UI**:
  - List all requests with timestamps and status codes
  - View request/response details with syntax highlighting
  - Chat-style view for requests with `messages` (Chat Completions format)
  - Delete all logs with one click
- **Health check**: `/healthz` endpoint for monitoring
- **Startup verification**: Tests upstream connectivity on startup

## Environment variables (.env)

- `UPSTREAM_BASE_URL` – Base URL for upstream API (default `https://api.openai.com`)
- `OPENAI_API_KEY` – Optional default key if clients don't send `Authorization`
- `PORT` – Port exposed by the container (default `8000`)
- `DATA_DIR` – Directory inside the container used for logs (default `/app/data`)

## Local development

You can also run locally with uvicorn:

```
pip install -r requirements.txt
export OPENAI_API_KEY=sk-...
uvicorn app.main:app --reload
```

Visit http://localhost:8000/ui

## API Endpoints

- `/` - Redirects to `/ui`
- `/ui` - Main web interface for browsing logged requests
- `/ui/requests/{id}` - Detailed view of a specific request
- `/ui/clear` - Clear all logged requests (POST)
- `/healthz` - Health check endpoint
- `/{path:path}` - Proxy any other path to upstream API

## Notes

- **Streaming support**: Event stream responses (`text/event-stream`) are properly forwarded and captured. The UI displays chat-style requests when present; streamed responses are shown as raw text unless they're valid JSON.
- **Security**: This is a minimal tool intended for debugging and inspection. Do not expose it publicly without authentication and rate limiting.
- **Data persistence**: Request logs are persisted in the `./data` directory which is mounted as a Docker volume.
- **Startup check**: On startup, the proxy tests connectivity by calling `/openai/v1/models` on the upstream API.
