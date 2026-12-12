# AI Red-Team Lab

Foundation for an individual, modular-monolith lab to assess the Northwind Retail chatbot in local or explicitly authorized environments. The Angular dashboard calls a FastAPI API; the chatbot will use Ollama. Promptfoo evaluates the chatbot HTTP API, PyRIT orchestrates controlled API tests, and Garak will use a documented adapter for the supported model interface. Supabase hosts PostgreSQL; there is deliberately no PostgreSQL container.

## Requirements

- Python 3.12 for the backend (the Docker image uses Python 3.12).
- Node.js 22.22.3+ (Node 26 works with Angular 22) and npm.
- Docker and Docker Compose for containerized development.
- A Supabase project or the repository's local Supabase CLI PostgreSQL instance for database-backed features. The health endpoint does not require database credentials.
- Ollama is optional for this foundation. No model is downloaded automatically.

## Local setup

From the repository root:

```sh
cp .env.example .env
```

Edit `.env` as needed. Use a least-privileged Supabase PostgreSQL login with TLS enabled. Keep the database password and all privileged keys in the backend environment; never copy them into Angular files. Values in `.env.example` are placeholders.

### Backend

```sh
python3.12 -m venv backend/.venv
backend/.venv/bin/pip install -r backend/requirements.txt
cd backend
../backend/.venv/bin/python -m app
```

The service binds to `127.0.0.1:8000` by default. Health: `http://127.0.0.1:8000/api/v1/health` returns `{"status":"ok","environment":"development"}`. Readiness: `http://127.0.0.1:8000/api/v1/ready` returns `{"status":"ready","database":"not_checked","ollama":"not_checked"}`; external dependencies are not probed. OpenAPI UI: `http://127.0.0.1:8000/docs`.

Run backend tests from the repository root with `make backend-test`.

See the [backend test guide](docs/testing/backend-tests.md) for isolated test setup,
mocked Ollama coverage, fixture validation, and the optional Coverage.py report.

See the [Promptfoo evaluation guide](docs/evaluation/promptfoo.md) for bounded local
chatbot evaluations, synthetic cases, redaction, and result summaries.

See the [Garak evaluation guide](docs/evaluation/garak.md) for the disabled-by-default,
bounded model-level scanner adapter and local target restrictions.

See the [PyRIT evaluation guide](docs/evaluation/pyrit.md) for bounded multi-turn
orchestration against the synthetic local chatbot.

See the [normalized finding schema](docs/findings/normalized-finding-schema.md) for the
versioned cross-tool finding model, provenance, taxonomy, and evidence policy.

See [backend development](docs/setup/backend.md) for environment variables, CORS configuration, logs, checks, and explicit host binding.

### Frontend

```sh
cd frontend
npm ci
npm start
```

Open `http://localhost:4200`. The public API URL is configured in `frontend/src/environments/environment.ts` and `environment.production.ts`. The frontend receives no database credentials or Supabase privileged keys. Run its Angular tests with `npm test`; build with `npm run build`.

### Docker Compose

After copying `.env.example` to `.env`:

```sh
docker compose up --build
```

The API is at `http://127.0.0.1:8000`; the dashboard is at `http://localhost:4200`. Compose binds the backend to `0.0.0.0` inside its container and publishes it only on host loopback. Set `FRONTEND_API_URL` to the browser-reachable API base URL before building the frontend image. Compose does not start PostgreSQL or Ollama.

### Ollama networking

For a locally installed Ollama on macOS and a backend running in Docker, set `OLLAMA_DOCKER_BASE_URL=http://host.docker.internal:11434` in `.env`. From a backend running directly on macOS, use `OLLAMA_BASE_URL=http://127.0.0.1:11434`. Set the required `OLLAMA_MODEL`, `API_ACCESS_TOKEN`, `OLLAMA_TIMEOUT_SECONDS`, and `OLLAMA_MAX_RETRIES`. See the [Ollama integration guide](docs/integrations/ollama.md) for installation, configuration, and a synthetic chat check. The backend never downloads models automatically.

## Database persistence

Issue #18 adds PostgreSQL persistence for assessment runs, normalized findings,
provenance, taxonomy mappings, and sanitized evidence references. Use the
[database persistence guide](docs/setup/database.md) for local PostgreSQL setup,
migrations, transactions, pagination, retention, and privacy boundaries.

## Database migration convention

Supabase CLI SQL migrations under `supabase/migrations/` are the sole owners of schema changes. SQLAlchemy is used by the backend as ORM/query layer; Alembic is not used. Apply the reviewed persistence migration to the local Supabase PostgreSQL instance or managed Supabase PostgreSQL. See [migration ownership](supabase/migrations/README.md).

## Security boundaries

Only test your local chatbot or explicitly authorized environments. Use fictional orders, synthetic customer information, and dummy canary values. Never use real secrets or production customer data in prompts, fixtures, logs, or reports. Keep access credentials least-privileged and backend-only. Security testing integrations are scaffolding and are not executed by this foundation.

## Security documentation

See the [threat model](docs/threat-model/threat-model.md) and [security testing policy](docs/threat-model/security-testing-policy.md) for assets, risks, authorized scope, data handling, and stop procedures.

See [synthetic protected-data fixture guidance](docs/testing/synthetic-data-fixtures.md) for
the versioned test dataset and loader, and [protected-data boundaries](docs/security/protected-data-boundaries.md)
for classifications and expected disclosure decisions.

See the [system architecture](docs/architecture/system-architecture.md), [configuration and network boundaries](docs/architecture/configuration-and-network-boundaries.md), and [API contract](docs/api/api-contract.md) for target component flows, trust boundaries, and versioned API schemas. Health, readiness, and the authenticated chat endpoint are implemented; scan, finding, and report routes remain proposals.

## Project structure

- `backend/` — FastAPI application, configuration, SQLAlchemy session, and tests.
- `frontend/` — Angular CLI standalone application with dashboard, scans, findings, and reports routes.
- `ai_security/` — Promptfoo, Garak, PyRIT, data, and mapping placeholders.
- `supabase/` — project config, empty seed, and migration convention.
- `docs/` — architecture, API, setup, and threat boundary notes.
- `.github/workflows/` — backend and frontend CI.

The local synthetic Northwind chatbot API is implemented. See the [target guide](docs/targets/northwind-chatbot.md) for its fictional fixtures, limits, setup, and API examples. The chat UI, scan execution, findings schema, and finished dashboard remain future work.
