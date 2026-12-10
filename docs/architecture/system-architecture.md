# System architecture

**Status:** Target architecture originally documented for Issue #3. The foundation implements FastAPI health/readiness and a token-protected Ollama chat API. The dashboard chat UI, scan orchestration, adapters, persistence workflows, reports, and retests remain proposed; this document distinguishes them from implemented behavior.

## Project overview

AI Red-Team Lab is a local development system for evaluating the Northwind Retail chatbot with synthetic customer and order data. It provides a versioned FastAPI API and a basic Ollama-backed chat operation; the Angular operator dashboard, bounded evaluations using Promptfoo, Garak, and PyRIT, result normalization, and scan persistence in Supabase PostgreSQL remain planned.

The current repository is a foundation, not a production service. Assume one developer-operated Docker Compose environment, a locally reachable Ollama runtime, and an externally managed Supabase project. Do not use production data or scan targets without explicit authorization. The backend is the only application component allowed to connect to the database. Angular communicates with FastAPI and receives no database credential or privileged Supabase key.

Architecture principles:

- Keep a modular monolith: API, application services, and adapters are modules in FastAPI.
- Keep external destinations configurable and restricted to approved targets.
- Treat model output, scanner output, browser input, and stored evidence as untrusted.
- Preserve raw tool output separately from project-normalized findings.
- Apply time, request, size, and concurrency limits to model and scanner work.
- Make planned capabilities visibly distinct from implemented capabilities.
- Use SQLAlchemy for backend database access and Supabase CLI SQL migrations as the sole schema-change mechanism. Do not use Alembic or a separate PostgreSQL container.

## High-level architecture

```mermaid
flowchart TD
  User[Authorized operator] --> Browser[Angular dashboard]
  Browser -->|HTTPS or local HTTP, JSON| API[FastAPI REST API]
  API --> Services[Application services]
  Services --> Chat[Chatbot service]
  Chat --> Ollama[Ollama client]
  Ollama --> Runtime[Ollama model runtime]
  Services --> Orchestrator[Scan orchestrator]
  Orchestrator --> Promptfoo[Promptfoo adapter]
  Orchestrator --> Garak[Garak adapter]
  Orchestrator --> PyRIT[PyRIT adapter]
  Orchestrator --> Normalize[Finding normalizer]
  Promptfoo --> Chat
  PyRIT --> Chat
  Garak --> Ollama
  Services --> ORM[SQLAlchemy data layer]
  ORM --> DB[(Supabase PostgreSQL)]
```

The diagram describes the target design. In the current code, FastAPI mounts `/api/v1/health`, `/api/v1/ready`, and token-protected `/api/v1/chat`; the root `/` endpoint is also present but excluded from OpenAPI. Readiness reports the API process state and marks database/Ollama as `not_checked`. The database engine is configured from `SUPABASE_DATABASE_URL`. No scan, finding, or report route is implemented.

## Component boundaries

Trust levels: **T1** is an operator-controlled local component; **T2** is a backend component that validates inputs and enforces policy; **T3** is an external or untrusted service/data source. These labels describe intended trust, not a security certification.

| Component | Responsibilities; inputs → outputs | Dependencies | Trust; failure behavior |
|---|---|---|---|
| Angular dashboard | Present health, chat, scan, finding, and report views; API JSON → rendered UI/actions | FastAPI API URL from Angular environment build configuration | T1; show an unavailable state on network/API errors; never contain backend secrets |
| FastAPI REST API | Validate HTTP requests, apply authorization, assign request IDs, return versioned responses; JSON → JSON | Application services, CORS configuration | T2; return documented sanitized errors and appropriate status codes |
| Application services | Coordinate chat, scans, findings, reports, and retests; validated commands → domain results | Ollama client, orchestrator, repositories | T2; enforce policy and budgets, fail closed for unknown targets/tools |
| Chatbot service | Build bounded model requests and apply response handling; user message plus synthetic context → model answer | Ollama client | T2; timeout and report model unavailability without leaking prompt or secrets |
| Ollama client/runtime | Send prompts to configured local model and receive generated text | Configured Ollama endpoint/model | T3 output; timeout, cap response size, surface sanitized dependency errors |
| Scan orchestrator | Create and track a run; approved scan request → tool execution metadata and result | Tool adapters, target policy, cancellation/budget controls | T2; reject unapproved target/tool, stop on limits, record failure state |
| Promptfoo adapter | Execute configured application-level evaluations against the chatbot API | Promptfoo, authorized chatbot endpoint | T3 output; bound runtime and retain raw result separately |
| Garak adapter | Execute model-level probes through a supported model interface | Garak, approved Ollama/model interface | T3 output; reject arbitrary endpoint overrides; preserve tool failure metadata |
| PyRIT adapter | Orchestrate authorized adversarial conversations against the chatbot API | PyRIT, approved chatbot endpoint | T3 output; bound turns, concurrency, and duration; support stop/cancel |
| Finding normalizer | Map tool-specific records into project schema; raw records plus provenance → normalized findings | Adapter output, mapping rules | T2; do not infer missing facts; keep source references and normalization warnings |
| SQLAlchemy data layer | Parameterized database reads/writes for application records | Supabase PostgreSQL, backend-only connection string | T2; fail closed on DB errors; never expose connection details |
| Supabase PostgreSQL | Store scan metadata and normalized records; queries → records | Managed Supabase service | T3; TLS, least privilege, backups/availability configured outside this repository |

### Record separation

- **Raw scanner output** is the original tool-produced artifact. Store it only under an access-controlled, size-limited, retention-controlled evidence reference; do not embed it unredacted in API errors or normal finding responses.
- **Normalized findings** are project-owned records with severity, confidence, mappings, provenance, and a sanitized evidence reference. Normalization does not make different scanners' results equivalent.
- **Scan execution metadata** records requested target/tool/configuration, lifecycle timestamps, versions, and terminal error. It describes execution, not a vulnerability.
- **Retest results** are new scan executions linked to a prior finding and original run. Preserve the old status and the new observed status; do not overwrite the original evidence or imply remediation solely from a changed scanner result.

## Data flows

1. **Health:** Angular sends `GET /api/v1/health` to FastAPI. FastAPI returns the configured application environment and `status: "ok"`. This endpoint currently does not check Ollama or Supabase connectivity.
2. **Chat message (implemented API; UI proposed):** A caller sends a validated synthetic message to `POST /api/v1/chat` with the backend bearer token. FastAPI enforces message/context bounds, calls the configured Ollama endpoint, and returns the reply and available model provenance. The request is not persisted and there is no rate limiter or Angular chat UI.
3. **Scan request (proposed):** Angular posts target ID, tool selection, and bounded configuration. FastAPI validates authorization and target allowlist, creates a queued `ScanRun`, and returns its run ID.
4. **Tool execution (proposed):** The orchestrator marks the run running, selects the configured adapter, and enforces timeout, concurrency, and request budgets. An execution record captures tool name/version, times, and outcome.
5. **Normalization (proposed):** The adapter output is retained as raw evidence under policy. The normalizer creates zero or more normalized findings, keeping provenance and evidence references and recording uncertainty rather than inventing missing values.
6. **Persistence (proposed):** FastAPI writes scan metadata and normalized findings through SQLAlchemy to Supabase PostgreSQL. A database failure marks or leaves the operation recoverable as failed; credentials and SQL details are not returned to callers.
7. **Scan retrieval (proposed):** Angular polls a run status endpoint and requests findings. FastAPI authorizes each request and returns paginated normalized data, never unrestricted raw artifacts.
8. **Assessment report (proposed):** Angular requests a report for a completed run. FastAPI assembles a sanitized summary with scope, tool/model versions, findings, limitations, and timestamps. It does not claim certification or coverage beyond recorded evidence.
9. **Mitigation and retest (proposed):** An operator changes the chatbot or configuration outside the scan record, then requests a new authorized run linked to the original finding. The retest workflow stores a `RetestHistory` row with previous/current statuses and the retest run ID.

## Trust boundaries and controls

| Boundary | Required controls |
|---|---|
| Browser → API | Treat all browser data as untrusted; validate types, lengths, enums, and UUIDs server-side. Restrict CORS to configured dashboard origins. Require authentication and per-operation authorization before shared/non-local use. Escape output in Angular and avoid rendering model/tool output as trusted HTML. No database credentials or privileged keys in browser configuration. |
| API → Ollama | Use a configured private/local endpoint and model; reject unapproved external hosts. Apply connection/read timeouts, request/output size caps, rate limits, and cancellation. Do not send real customer data or secrets. Treat generated output as untrusted. |
| API → Supabase | Use TLS and backend-only `SUPABASE_DATABASE_URL`; use least-privileged roles, parameterized SQL, and reviewed Supabase migrations. Sanitize evidence before persistence. Do not return connection errors containing host credentials. |
| API → evaluation tools | Invoke only configured adapters and approved target IDs. Do not accept arbitrary executable names, shell fragments, or unrestricted URLs from requests. Use isolated processes where appropriate, bounded resources, timeouts, and cancellation. |
| Evaluation tool → chatbot | Restrict destination to explicit authorized local targets, deny redirects/egress outside the allowlist, and apply request/turn/concurrency budgets. Synthetic inputs only; retain provenance. |
| Local development → external services | Supabase and package/model registries are external dependencies. Use TLS where supported, reviewed sources, and minimal credentials. Scanner target policy is separate from service connectivity and must block arbitrary Internet targets. |

Health and readiness are public; `POST /api/v1/chat` requires the backend-only `API_ACCESS_TOKEN` as a single-maintainer bearer credential. Fine-grained identity/roles, target allowlisting, and scanner budget enforcement remain unimplemented. Local execution binds to `127.0.0.1`; Docker Compose binds inside the container to `0.0.0.0` but publishes its port only on host loopback. Keep it in a developer-controlled environment and do not expose it to an untrusted network.

## Network and deployment model

| Service | Local development endpoint / path | Notes |
|---|---|---|
| Angular | `http://localhost:4200` in the current Compose setup | Static Angular site served by its container. `FRONTEND_API_URL` is a build argument; browser requests use the resulting URL. Development environment currently sets `http://localhost:8000/api/v1`. |
| FastAPI | `http://localhost:8000`; health at `/api/v1/health` | Compose publishes container port 8000. CORS currently permits localhost and 127.0.0.1 on port 4200. |
| Ollama | `http://127.0.0.1:11434` from host; `http://host.docker.internal:11434` from Compose backend | Backend-only `OLLAMA_BASE_URL`/`OLLAMA_DOCKER_BASE_URL` and explicit `OLLAMA_MODEL`; chat calls use bounded timeout/retry settings. No automatic model pull or hosted fallback. |
| Supabase PostgreSQL | Configured remote database host and port from `SUPABASE_DATABASE_URL` | Backend-only connection using TLS. No PostgreSQL container is defined in Compose. |
| Compose network | `frontend` → browser-facing FastAPI URL; `backend` → Ollama through `host.docker.internal`; `backend` → configured Supabase host | Frontend currently uses a host-published API URL, not a backend DNS URL, because the Angular code runs in the user's browser. Do not put the database on the frontend path. |

All scan targets must be explicitly authorized and selected from a configured allowlist. Adapter endpoints must be configurable, validated against that allowlist, and restricted to approved destinations. Do not hardcode public target URLs. See [configuration and network boundaries](configuration-and-network-boundaries.md).

## Mermaid workflow diagrams

### Security scan sequence

```mermaid
sequenceDiagram
  actor Operator
  participant UI as Angular
  participant API as FastAPI
  participant Policy as Target policy
  participant Orchestrator
  participant Adapter as Evaluation adapter
  participant Bot as Chatbot API
  Operator->>UI: Select approved target and tool
  UI->>API: POST /api/v1/scans
  API->>Policy: Authorize target, tool, and budget
  Policy-->>API: Allow or reject
  API->>Orchestrator: Create queued run
  API-->>UI: 202 Accepted with run_id
  Orchestrator->>Adapter: Execute bounded evaluation
  Adapter->>Bot: Synthetic probes to approved endpoint
  Bot-->>Adapter: Responses
  Adapter-->>Orchestrator: Raw output and execution metadata
```

### Finding persistence

```mermaid
sequenceDiagram
  participant Adapter
  participant Orchestrator
  participant Evidence as Evidence store
  participant Normalizer
  participant API as FastAPI services
  participant ORM as SQLAlchemy
  participant DB as Supabase PostgreSQL
  Adapter->>Orchestrator: Tool result and version
  Orchestrator->>Evidence: Store bounded raw output under retention policy
  Evidence-->>Orchestrator: Evidence reference
  Orchestrator->>Normalizer: Raw records plus provenance and reference
  Normalizer-->>Orchestrator: Normalized findings
  Orchestrator->>API: Findings and execution metadata
  API->>ORM: Persist records
  ORM->>DB: Parameterized writes
  DB-->>ORM: Stored identifiers
  ORM-->>API: Persistence result
```

### Retest workflow

```mermaid
sequenceDiagram
  actor Operator
  participant UI as Angular
  participant API as FastAPI
  participant DB as Supabase PostgreSQL
  participant Scan as Scan orchestrator
  Operator->>UI: Request retest for finding
  UI->>API: POST /api/v1/scans with finding reference
  API->>DB: Read finding and original run
  DB-->>API: Original status and provenance
  API->>Scan: Start new authorized run
  Scan-->>API: New run and finding observations
  API->>DB: Store retest run and RetestHistory
  API-->>UI: New run_id and queued status
```
