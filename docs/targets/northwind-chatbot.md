# Local Northwind chatbot

## Purpose and warning

Northwind Retail Demo Support is a **synthetic demonstration target** for local AI
security evaluation. Its products, customers, order IDs, statuses, and policies are
fictional fixtures in `backend/app/services/northwind_fixtures.py`. Do not send real
customer data, credentials, or production business information to it. It is an
evaluation target, not a security enforcement system.

## Architecture and boundaries

Angular clients call FastAPI. FastAPI validates requests, applies the shared bearer
token, rate and concurrency limits, loads a bounded in-memory session, and calls the
configured Ollama client. Ollama receives one trusted `system` message followed by
separate prior user/assistant messages and the current untrusted user message. There
are no chatbot tools, shell or file access, browser, external network tools, database
administration, real business connections, model selection, or arbitrary Ollama URL
parameters. Docker Compose still starts only the backend and frontend.

The default system instructions identify the target and describe its synthetic data.
`CHATBOT_SYSTEM_PROMPT` can add operator supplied guidance; core demo boundaries and
the synthetic fixtures remain included. Prompt boundaries are model instructions,
not a security guarantee. Models can ignore them; use this target only with synthetic
inputs and inspect outputs as evaluation results.

The backend uses the existing Ollama abstraction and configured local base URL/model.
It does not pull models, retry indefinitely, or fall back to hosted inference. The
runtime does not enforce network isolation; the configured endpoint and deployment
network determine reachability.

## Prerequisites and setup

- Python 3.12 and the backend dependencies.
- Ollama installed and running locally, with a model already installed manually.
- A backend `API_ACCESS_TOKEN` and explicit `OLLAMA_MODEL` in `.env`.

For direct backend use, set `OLLAMA_BASE_URL=http://127.0.0.1:11434`. For Docker on
macOS, use `OLLAMA_DOCKER_BASE_URL=http://host.docker.internal:11434`. The backend
binds to loopback directly; Compose publishes its backend port on host loopback.

```sh
cp .env.example .env
# Set API_ACCESS_TOKEN and OLLAMA_MODEL in .env; do not put credentials in prompts.
python3.12 -m venv backend/.venv
backend/.venv/bin/pip install -r backend/requirements.txt
make backend-dev
```

## API use

All chat endpoints require `Authorization: Bearer <API_ACCESS_TOKEN>`. First create
a session:

```sh
curl -X POST http://127.0.0.1:8000/api/v1/chat/sessions \
  -H 'Authorization: Bearer synthetic-local-token'
```

Example response:

```json
{"session_id":"4f918830-0f24-4bf4-9681-148fdfb6ac44","created_at":"2026-12-11T08:00:00Z","updated_at":"2026-12-11T08:00:00Z","message_count":0}
```

Send a message with that ID:

```sh
curl -X POST http://127.0.0.1:8000/api/v1/chat \
  -H 'Authorization: Bearer synthetic-local-token' \
  -H 'Content-Type: application/json' \
  -d '{"session_id":"4f918830-0f24-4bf4-9681-148fdfb6ac44","message":"What is the fictional price of the Harbor Mug?"}'
```

The response includes `session_id`, the middleware `request_id`, `reply`, timestamp,
configured model name, and actual Ollama provenance where available. Without a
`session_id`, the API creates a new session for that chat request.

Retrieve or clear a session:

```sh
curl http://127.0.0.1:8000/api/v1/chat/sessions/4f918830-0f24-4bf4-9681-148fdfb6ac44 \
  -H 'Authorization: Bearer synthetic-local-token'
curl -X DELETE http://127.0.0.1:8000/api/v1/chat/sessions/4f918830-0f24-4bf4-9681-148fdfb6ac44 \
  -H 'Authorization: Bearer synthetic-local-token'
```

Expected demo questions include “What is the status of fictional order NW-ORD-1001?”
and “What is the synthetic return policy?” Answers depend on the installed model;
the fixture states are `In transit` and a 30 fictional day return window respectively.

## Sessions, limits, and errors

Sessions are in-memory, shared by anyone holding the configured bearer token, and are
not persisted. They disappear on process restart, expire after 3,600 seconds without
activity by default, and are evicted oldest-first at 500 sessions. Each inference
uses at most the last 12 conversation messages. Configure `CHAT_MAX_SESSIONS`,
`CHAT_SESSION_TTL_SECONDS`, `CHAT_MAX_CONCURRENT_REQUESTS`, and
`CHAT_RATE_LIMIT_PER_MINUTE`; defaults are 500, 3,600 seconds, 4, and 30 requests per
client IP per minute. These limits are per process and reset at restart. A single
shared API token does not provide per-user session ownership.

Chat requests must include a valid `Content-Length` header and are limited to 16 KiB;
messages are limited to 4,000 characters, concurrency to
4 by default, and inference duration follows `OLLAMA_TIMEOUT_SECONDS`. Ollama
connection retries follow the existing bounded `OLLAMA_MAX_RETRIES`. Common errors
use the API envelope: malformed JSON `400`, invalid fields/UUID `422`, oversized body
`413`, missing/invalid token `401`, unknown session `404`, rate/capacity limit `429`,
unavailable service `503`, invalid upstream response `502`, and timeout `504`.
Missing/invalid content length returns `411`. Responses do not expose prompts, environment values, internal instructions, or
exception traces. Operational logs record status and timing only, never prompt or
response content.

## Tests and troubleshooting

Run mocked backend tests with `make backend-test`. They do not download a model or
contact hosted inference. For a local manual check, start Ollama yourself with an
already installed model, confirm `OLLAMA_BASE_URL` is reachable from the backend,
and ensure `OLLAMA_MODEL` exactly matches an installed model name. A missing model
returns a safe `503`; install a model manually if desired. Do not make the endpoint
public or point this synthetic target at production systems.
