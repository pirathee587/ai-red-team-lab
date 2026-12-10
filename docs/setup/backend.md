# Backend development

The backend uses Python 3.12, FastAPI, Pydantic Settings, and Uvicorn. It owns application-side database access and communicates with Ollama through a backend service. Health and readiness are public; the chat route requires the backend-only `API_ACCESS_TOKEN`. Scan execution and database-backed application routes are not implemented.

## Set up a local environment

From the repository root:

```sh
cp .env.example .env
python3.12 -m venv backend/.venv
backend/.venv/bin/pip install -r backend/requirements.txt
```

The application loads environment variables and the repository-root `.env`; process environment variables take precedence. `.env.example` contains placeholders. Leave `SUPABASE_DATABASE_URL` empty unless a later database-backed feature requires it. Never copy real secrets into `.env.example`, tests, logs, or Angular configuration. The `.env` file is ignored by Git.

Set `OLLAMA_MODEL` to a model already installed in your local Ollama instance, and set `API_ACCESS_TOKEN` to a private random value. The token protects `POST /api/v1/chat`; keep it in the backend environment only and never include it in Angular configuration. See the [Ollama integration guide](../integrations/ollama.md) for generating a token and testing a synthetic prompt.

For a developer-run server, the safe default is `BACKEND_HOST=127.0.0.1` and `BACKEND_PORT=8000`. The default CORS origins are the Angular development origins `http://localhost:4200` and `http://127.0.0.1:4200`. To configure another explicit origin, set `CORS_ALLOWED_ORIGINS` to a JSON array of origins, for example:

```dotenv
CORS_ALLOWED_ORIGINS=["http://localhost:4200","https://dashboard.example.test"]
```

Wildcards, paths, credentials, and non-HTTP(S) origins are rejected. CORS allows only `GET`, `POST`, and `OPTIONS`, and the `Content-Type`, `Authorization`, and `X-Request-ID` headers.

When `APP_ENV=production`, `CORS_ALLOWED_ORIGINS` must be explicitly set; the development localhost defaults are not silently used for production.

## Run the API

From the repository root:

```sh
cd backend
../backend/.venv/bin/python -m app
```

The API binds to `127.0.0.1:8000`. Health and readiness are unauthenticated; chat requires the configured bearer token. To bind to a different interface, explicitly set `BACKEND_HOST` in the environment or `.env`; non-loopback binding exposes health/readiness and should be used only in a controlled environment. The default port is `8000`; set `BACKEND_PORT` to another valid port if needed.

Check process health:

```sh
curl --fail http://127.0.0.1:8000/api/v1/health
```

Expected response (the environment value follows `APP_ENV`):

```json
{"status":"ok","environment":"development"}
```

Check API-process readiness:

```sh
curl --fail http://127.0.0.1:8000/api/v1/ready
```

Expected response:

```json
{"status":"ready","database":"not_checked","ollama":"not_checked"}
```

Readiness means the process can serve the currently implemented API. It does not probe Supabase or Ollama, so `not_checked` is explicit and is not a claim that either dependency is available.

FastAPI's generated API schema and interactive docs are at `http://127.0.0.1:8000/openapi.json` and `http://127.0.0.1:8000/docs`.

## Logs

Application logs are JSON lines written to standard output with timestamp, level, logger, message, and request ID when available. Request bodies and exception messages are not logged. Known password, token, authorization, and database-URL patterns are redacted. For Docker Compose, inspect output with:

```sh
docker compose logs -f backend
```

For local execution, logs appear in the terminal running the backend.

## Tests and checks

From the repository root:

```sh
make backend-test
backend/.venv/bin/ruff check backend/app backend/tests
backend/.venv/bin/ruff format --check backend/app backend/tests
backend/.venv/bin/mypy backend/app backend/tests
```

The test suite uses only synthetic values and does not require Supabase credentials, Ollama, or external scan targets.

## Docker Compose binding

Compose overrides the container bind address to `0.0.0.0` because a process inside the container must listen on the container interface. It publishes the backend port only on host loopback (`127.0.0.1`). Health and readiness remain public, while chat requires `API_ACCESS_TOKEN`; the token must stay in the backend environment. Do not publish the API on a public interface. Compose does not add PostgreSQL or Ollama services.
