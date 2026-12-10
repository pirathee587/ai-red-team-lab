# Configuration and network boundaries

**Status:** Documents current settings and target configuration for future adapters. The chat route uses a single backend-only bearer token; broader user/role authentication, Promptfoo, Garak, PyRIT, target allowlists, and evidence-retention jobs are not implemented.

## Configuration classes

| Class | Examples | Where it may live | Exposure rule |
|---|---|---|---|
| Public frontend configuration | FastAPI API base URL | Angular environment/build argument such as `FRONTEND_API_URL` | Visible to every browser user; URL only, never credentials |
| Backend-only secrets | `SUPABASE_DATABASE_URL`; any future service token | Untracked root `.env` for local Compose, deployment secret manager in hosted environments | Backend process only; redact from logs/errors; never Angular or source control |
| Local development configuration | `APP_ENV`, host/port, local Ollama URL/model | Root `.env` or process environment; documented by `.env.example` | Safe defaults only; do not put live secrets in example files |
| Test-run configuration | Approved target ID, tool, bounded case/duration limits, synthetic fixtures | Explicit test invocation/configuration and test environment | Must be synthetic and target-allowlisted; no real credentials or customer data |

Do not store a real secret in a fixture, snapshot, example, frontend environment, or committed configuration. A checked-in `.env.example` may contain placeholders only. If a database password contains reserved URL characters, percent-encode those characters before constructing a connection URL; keep the actual password only in the untracked `.env` or a secret manager.

## Existing backend settings

`backend/app/core/config.py` uses Pydantic Settings, reads the repository-root `.env`, and allows process environment values. Settings are case-insensitive; unknown settings are ignored. Compose forwards these settings to the backend container.

| Setting | Current default/example | Classification and boundary |
|---|---|---|
| `APP_ENV` | `development` | Local backend setting; avoid returning deployment internals beyond the current health response's environment string. |
| `BACKEND_HOST` | `127.0.0.1` for local execution; Compose explicitly sets `0.0.0.0` inside its container | Local execution binds only to loopback. Compose publishes the backend port on host loopback only; the container bind is required for Docker's host-published port to reach it. |
| `BACKEND_PORT` | `8000` | Local published API port. |
| `SUPABASE_DATABASE_URL` | Empty unless configured | Backend-only secret; SQLAlchemy connection to managed Supabase PostgreSQL. Use TLS (`sslmode=require` in example) and least privilege. |
| `SUPABASE_URL` | Project URL placeholder | Backend configuration; do not treat as a credential. Not currently used by application routes. |
| `SUPABASE_ANON_KEY` | Empty | Backend setting in this foundation, wrapped as a secret; do not send it to Angular. No current route uses it. Never place a service-role/privileged key here or in frontend code. |
| `API_ACCESS_TOKEN` | Empty placeholder | Backend-only bearer token used by `POST /api/v1/chat`. Generate a private local value; never place it in Angular. Production startup requires a non-empty value. |
| `OLLAMA_BASE_URL` | `http://127.0.0.1:11434` for local execution | Backend-only endpoint; validated HTTP(S) origin without credentials/path. Explicit remote endpoints must be authorized. |
| `OLLAMA_DOCKER_BASE_URL` | `http://host.docker.internal:11434` in the Compose example | Compose-only network alias for the host Ollama process. A remote Compose endpoint must be explicitly configured and authorized here. |
| `OLLAMA_MODEL` | `llama3.2:latest` example; required setting | Explicit model name. The backend never pulls or downloads it. Resolve and record returned model/digest when available. |
| `OLLAMA_TIMEOUT_SECONDS` | `60` seconds | Validated HTTP request timeout. |
| `OLLAMA_MAX_RETRIES` | `2` | Maximum additional attempts for connection failures only; valid range 0–5. |

The root and backend `.env.example` files show placeholders and setting names. Local `.env` files are ignored by Git. The Angular production environment currently also contains `http://localhost:8000/api/v1`; Compose's `FRONTEND_API_URL` is a frontend build argument. A deployment must supply the correct public API base URL at build time; localhost is only meaningful for a browser on the same developer machine.

## Frontend API base URL

`FRONTEND_API_URL` is public configuration because it is compiled into the Angular application. Current development URL is `http://localhost:8000/api/v1`; current production environment source also has that placeholder. Change it for a deployed environment. Do not add Supabase connection strings, database passwords, privileged keys, or private scanner credentials to `frontend/src/environments/*` or the build arguments.

The Angular application communicates only with FastAPI. Browser code must not access Supabase directly for application records. CORS is currently restricted in FastAPI to `http://localhost:4200` and `http://127.0.0.1:4200`, with credentials disabled. Configure an exact origin list for any future deployment.

## Supabase and migration boundary

FastAPI accesses Supabase PostgreSQL through SQLAlchemy using `SUPABASE_DATABASE_URL`. Angular has no database connection. Docker Compose defines no PostgreSQL service. The repository's Supabase CLI configuration (`supabase/config.toml`) declares project ID and local API/database/Studio ports; actual schema changes belong in reviewed SQL migrations managed by the Supabase CLI, as documented in `supabase/migrations/README.md`. SQLAlchemy is the ORM/query layer, not the migration owner; do not introduce Alembic. At the time of this document, the repository has migration guidance but no application-table migration files.

Use TLS, a least-privileged database role, parameterized SQL, and careful pooling. Keep credentials out of query logs, health output, API errors, and shell history. Supabase account policy, backups, network access, and role grants must be configured and reviewed outside this codebase.

## Ollama configuration

`OLLAMA_BASE_URL`, `OLLAMA_MODEL`, `OLLAMA_TIMEOUT_SECONDS`, and `OLLAMA_MAX_RETRIES` configure the backend's model runtime. Local execution defaults to `http://127.0.0.1:11434`; Compose uses `OLLAMA_DOCKER_BASE_URL` (the example points to `host.docker.internal`). Never accept a URL from a chat request. The configured URL is validated at startup. A remote endpoint must be an explicit operator choice, authorized for the test, and use HTTPS where available; there is no hosted-provider fallback. The client disables environment proxy discovery and does not follow redirects.

The chat route uses `API_ACCESS_TOKEN` as a single-maintainer bearer credential because the API contract requires authorization. It remains backend-only, is compared in constant time, and must not be included in Angular configuration or application logs. This is not a multi-user identity or role system.

## Evaluation adapter configuration (proposed)

Adapters are not currently configured or implemented. Add explicit backend-only settings when implementing each adapter; requests should select a known `target_id` and safe options, not pass arbitrary URLs or commands.

| Adapter | Required configuration direction | Restrictions |
|---|---|---|
| Promptfoo | Adapter enabled flag, pinned/recorded version, configured local chatbot target ID, per-run case and duration limits, working directory/artifact policy | Application-level evaluations target only the authorized chatbot API. No arbitrary provider URL, shell option, or external target from user input. |
| Garak | Adapter enabled flag, pinned/recorded version, approved model-interface ID, probe selection allowlist, duration/output limits | Model-level evaluation through the documented local Ollama interface. Reject arbitrary host/model endpoints and unreviewed probe suites. |
| PyRIT | Adapter enabled flag, pinned/recorded version, approved chatbot target ID, turn/concurrency/request budgets, cancellation control | Adversarial orchestration remains synthetic, local, rate-bounded, and stoppable. No arbitrary target selection. |

Record the effective non-secret configuration snapshot, tool version, and model version with each run. Omit secret values, tokens, and environment dumps. Store raw artifacts only through a configured evidence mechanism with access control and retention limits.

## Timeouts, scan limits, logging, and retention

Ollama requests use `OLLAMA_TIMEOUT_SECONDS=60` and retry connection failures at most `OLLAMA_MAX_RETRIES=2` times by default. HTTP errors, timeouts, cancellation, invalid requests, and malformed responses are not retried. Scanner budgets and evidence cleanup remain future work. Future scan limits should include maximum duration, requests/cases/turns, concurrency, prompt and response size, and total artifact size. Enforce limits in the backend, not only in the UI or tool configuration.

Local FastAPI execution binds to `127.0.0.1` by default. Docker Compose sets the container's `BACKEND_HOST` to `0.0.0.0` so the frontend/host-published port can reach it, but publishes that port only on `127.0.0.1` of the host. A custom non-local host must be an explicit `BACKEND_HOST` setting and requires a deliberate network/security review.

Logs should use a request ID and include lifecycle events, component, safe error code, and elapsed time. Do not log authorization headers, database URLs/passwords, full prompts, complete model outputs, or raw scanner payloads. If diagnostic content is necessary, redact and size-limit it.

Evidence retention needs an explicit period, access policy, deletion process, and verification. Keep evidence references in findings, not raw output copies. Retention is not yet implemented; until it is, keep only synthetic data and avoid storing raw artifacts beyond the local run's necessary scope.

## Network paths and target authorization

| Source → destination | Current/proposed path | Boundary rules |
|---|---|---|
| Browser → FastAPI | Browser uses `FRONTEND_API_URL`, currently `http://localhost:8000/api/v1` | Exact CORS origin; API validates all input. Chat requires the backend bearer token; health/readiness are public. Remain local/developer-only. |
| FastAPI container → Ollama | `host.docker.internal:11434` in Compose | Configured local runtime; no arbitrary client endpoint or public target. Timeout and size limits required. |
| FastAPI → Supabase PostgreSQL | Host and port from backend-only `SUPABASE_DATABASE_URL` | TLS, least privilege, and reviewed SQL migrations. No frontend route. |
| Evaluation adapters → chatbot/model | Configured target ID resolves to approved local service | Explicit written authorization, allowlist, redirect/egress restrictions, synthetic data, bounded run, stop control. |
| Development tools → package/model registries | External network as required for install/update | Review source and versions; registry access does not authorize scanning those hosts. |

Every scan target must be explicitly authorized. Reject unrecognized targets before execution, do not follow redirects to an unapproved destination, and restrict outbound network paths where possible. Never hardcode a public target URL or treat access to an endpoint as permission to test it.
