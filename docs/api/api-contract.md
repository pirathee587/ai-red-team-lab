# Versioned API contract

**Status:** Contract for `/api/v1`. Health, readiness, and local synthetic Northwind chat/session endpoints are implemented. Scans, findings, and reports remain proposals and must not be treated as available until implemented and verified against generated FastAPI OpenAPI.

## Contract conventions

- Base path: `/api/v1`; JSON request and response bodies use UTF-8.
- UUID fields use canonical UUID strings. Timestamps are UTC RFC 3339 strings, preferably with `Z`.
- Lists use `items`, `limit`, `offset`, and `total`; default limit 50, maximum 100 unless endpoint specifies otherwise.
- Chat requires a backend-configured bearer token (`API_ACCESS_TOKEN`). The token is for the single local maintainer and must never be sent to Angular. Health and readiness remain public and unauthenticated. Fine-grained user/role authorization for future scan and finding routes remains proposed; keep the service local-only until implemented.
- All request values are untrusted. Validate UUID syntax, bounds, enums, target authorization, tool selection, and configuration on the server.
- API errors use the common envelope below. Never include credentials, internal secrets, stack traces, SQL connection strings, or unsanitized sensitive tool output.
- The implemented middleware accepts a syntactically valid UUID `X-Request-ID`, normalizes it, or generates a new UUID when absent/invalid. It returns the chosen ID in the `X-Request-ID` response header and includes the same ID in error bodies.

## Common schemas

### ErrorResponse

```json
{
  "error_code": "invalid_request",
  "message": "The request could not be accepted.",
  "details": [{"field": "tool_name", "reason": "Unsupported tool."}],
  "request_id": "4f918830-0f24-4bf4-9681-148fdfb6ac44",
  "timestamp": "2026-05-01T12:30:00Z"
}
```

`details` is a list of safe field-level reasons or may be empty. `request_id` is an opaque correlation UUID. Error messages must not expose implementation details.

### Enumerations

- Severity: `Critical`, `High`, `Medium`, `Low`, `Informational`.
- Scan status: `queued`, `running`, `completed`, `failed`, `cancelled`.
- Finding status (separate lifecycle): `open`, `confirmed`, `false_positive`, `accepted_risk`, `remediated`, `reopened`. A finding status records triage/remediation state; a scan status records execution lifecycle.
- Confidence: decimal from 0 through 1, inclusive. Confidence expresses evidence strength; severity expresses potential impact. Neither sets finding status.

### ScanRun response object

```json
{
  "run_id": "89c5ca2f-3282-4ab4-8fc0-38dd8843f168",
  "status": "queued",
  "target_id": "northwind-local",
  "tool_name": "promptfoo",
  "tool_version": null,
  "model_name": "llama3.2:latest",
  "model_version": null,
  "started_at": null,
  "completed_at": null,
  "created_at": "2026-05-01T12:30:00Z",
  "updated_at": "2026-05-01T12:30:00Z",
  "summary": null,
  "error_code": null,
  "error_message": null
}
```

`configuration_snapshot` is stored for auditability but is omitted from ordinary responses unless a future authorized detail view explicitly defines safe fields. Secret values must never be included. Error fields are null except for failed runs and contain sanitized descriptions only.

### Finding response object

```json
{
  "finding_id": "5c837f52-f4a2-4777-89b2-e9801fa19acd",
  "run_id": "89c5ca2f-3282-4ab4-8fc0-38dd8843f168",
  "title": "Synthetic order detail disclosed",
  "description": "The response included a protected synthetic order field.",
  "severity": "Medium",
  "confidence": 0.82,
  "status": "open",
  "category": "sensitive_information_disclosure",
  "owasp_mapping": ["LLM02:2026"],
  "mitre_atlas_mapping": ["AML.T0024"],
  "evidence_reference": "evidence://89c5ca2f-3282-4ab4-8fc0-38dd8843f168/1",
  "provenance": {"tool_name": "promptfoo", "tool_version": "recorded-at-runtime", "normalizer_version": "1"},
  "remediation": "Minimize chatbot context and verify authorization before returning order fields.",
  "created_at": "2026-05-01T12:35:00Z"
}
```

Evidence references are opaque and access-controlled; they do not expose filesystem paths or raw output URLs.

### Pagination

List responses use `{"items": [], "limit": 50, "offset": 0, "total": 0}`. `limit` must be 1–100 and `offset` nonnegative. Unknown query parameters may be ignored or rejected consistently by the implementation; do not silently treat invalid values as valid.

## Normalized persisted data models (conceptual)

These are target domain schemas, not current SQL tables. UUIDs are canonical UUIDs; timestamps are UTC RFC 3339. Supabase CLI migrations will own the eventual schema; SQLAlchemy will map/query it. Nullability below is intentional.

### ScanRun

| Field | Type | Required | Meaning |
|---|---|---:|---|
| `run_id` | UUID | yes | Stable run identity |
| `status` | ScanStatus | yes | `queued`, `running`, `completed`, `failed`, or `cancelled` |
| `target_id` | string | yes | Configured authorized target identifier, never an arbitrary submitted URL |
| `tool_name` | string enum | yes | `promptfoo`, `garak`, or `pyrit` |
| `tool_version` | string or null | yes | Resolved version when available |
| `model_name` | string or null | yes | Selected model, if applicable |
| `model_version` | string or null | yes | Resolved model version/digest when available |
| `started_at` | timestamp or null | yes | Execution start; null before execution |
| `completed_at` | timestamp or null | yes | Terminal time; null while nonterminal |
| `created_at`, `updated_at` | timestamp | yes | Record lifecycle timestamps |
| `configuration_snapshot` | object | yes | Effective non-secret configuration; secrets must be removed |
| `summary` | object or null | yes | Sanitized aggregate counts/summary |
| `error_code` | string or null | yes | Stable safe terminal error code |
| `error_message` | string or null | yes | Sanitized, bounded message |

### Finding

| Field | Type | Required | Meaning |
|---|---|---:|---|
| `finding_id`, `run_id` | UUID | yes | Finding identity and source run |
| `title`, `description` | string | yes | Bounded sanitized human-readable summary |
| `severity` | Severity | yes | Potential impact, using the defined five levels |
| `confidence` | decimal 0–1 or null | yes | Strength of evidence; null when the source provides no defensible confidence value |
| `status` | FindingStatus | yes | Triage/remediation lifecycle, independent of run status |
| `category` | string | yes | Project category; tool-specific categories may be preserved in provenance |
| `owasp_mapping`, `mitre_atlas_mapping` | string arrays | yes | Zero or more cited taxonomy identifiers; empty when unknown |
| `evidence_reference` | opaque string or null | yes | Access-controlled pointer to separately stored, redacted evidence |
| `provenance` | object | yes | Source tool/version, normalizer version, and source record identifier where available |
| `remediation` | string or null | yes | Suggested action, not proof of remediation |
| `created_at` | timestamp | yes | First normalized record time |

### ToolExecution

| Field | Type | Required | Meaning |
|---|---|---:|---|
| `execution_id`, `run_id` | UUID | yes | Execution identity and containing run |
| `tool_name`, `tool_version` | string | yes | Adapter/tool identity and resolved version where available |
| `execution_status` | `queued`, `running`, `completed`, `failed`, `cancelled` | yes | Lifecycle of this individual tool invocation |
| `started_at`, `completed_at` | timestamp or null | yes | Execution times |
| `raw_output_reference` | opaque string or null | yes | Restricted reference to original tool output, not its inline contents |
| `error_details` | object or null | yes | Sanitized safe error code/details only |

### RetestHistory

| Field | Type | Required | Meaning |
|---|---|---:|---|
| `retest_id` | UUID | yes | Retest link identity |
| `finding_id` | UUID | yes | Finding being re-evaluated |
| `original_run_id`, `retest_run_id` | UUID | yes | Initial and new execution identities |
| `previous_status`, `current_status` | FindingStatus | yes | Finding lifecycle state before/after reviewed retest |
| `retested_at` | timestamp | yes | Time retest outcome was recorded |

### Raw output, provenance, and normalization

Raw Promptfoo/Garak/PyRIT output remains a separate artifact referenced by `raw_output_reference` or `evidence_reference`; a normalized Finding contains the common schema and sanitized evidence pointer, not a copy of the original artifact. Preserve tool name/version, source record ID, normalizer version, and model/target context when available. Redact secrets and personal data before evidence storage or report output, size-limit artifacts, and restrict access/retention. Confidence must reflect tool evidence and should not be fabricated when absent; use a documented conservative mapping or `null`. Different scanners may observe different behaviors and do not produce equivalent evidence. Deduplicate only through an explicit stable fingerprint/correlation policy; retain source records and do not merge away provenance.

## Endpoints

### `GET /api/v1/health`

- **Purpose:** Report that the API process responds. It is not a dependency/readiness check.
- **Implementation state:** Implemented in `backend/app/api/v1/routes/health.py`.
- **Authorization:** Currently public and unauthenticated; return no sensitive configuration.
- **Request:** No body or required parameters.
- **Response (200):** `{"status":"ok","environment":"development"}`. Both fields are required strings under the current Pydantic response model.
- **Errors:** `500` only for an unexpected server failure; do not expose traceback.

### `GET /api/v1/ready`

- **Purpose:** Report whether this API process is ready to serve its currently implemented workload.
- **Implementation state:** Implemented in `backend/app/api/v1/routes/health.py`.
- **Authorization:** Public and unauthenticated; response contains no secret or dependency address.
- **Request:** No body or required parameters.
- **Response (200):** `{"status":"ready","database":"not_checked","ollama":"not_checked"}`. This means the API process can serve the foundation endpoints. Database and Ollama are explicitly not checked; readiness makes no claim that they are available.
- **Errors:** `500` only for an unexpected server failure; do not expose traceback.

### `POST /api/v1/chat`

- **Purpose:** Send one message to the synthetic Northwind chatbot through FastAPI and the configured Ollama client.
- **Implementation state:** Implemented in `backend/app/api/v1/routes/chat.py`; details: [Local Northwind chatbot](../targets/northwind-chatbot.md).
- **Authorization:** `Authorization: Bearer <API_ACCESS_TOKEN>`. The value is backend-only. If no token is configured, the endpoint returns `503`; missing or incorrect tokens return `401`.
- **Request schema:** `{ "message": string (required, 1–4000 chars), "session_id": UUID|null (optional) }`. Omitting the session creates a new bounded session.
- **Validation:** Reject blank/oversized messages, malformed UUIDs, bodies over 16 KiB, and unsupported fields. User text is passed separately as an untrusted user message.
- **Success:** `200` with `{ "session_id": UUID, "request_id": UUID, "reply": string, "model_name": string, "created_at": timestamp, "provenance": InferenceProvenance }`.
- **InferenceProvenance:** Includes configured and returned model names, optional model digest and Ollama server version, request start/completion timestamps, duration, completion status, optional prompt/completion token counts, and retry count. Unknown values are null.
- **Errors:** `400` malformed JSON; `401` missing/invalid bearer token; `411` missing/invalid `Content-Length`; `413` body limit; `422` schema/length validation; `429` rate/concurrency limit; `502` Ollama API or malformed response; `503` chat token not configured, Ollama unavailable, or configured model unavailable; `504` request timeout; `500` unexpected sanitized failure. No request or output text is returned in error details.
- **Error example:** `{ "error_code":"ollama_unavailable", "message":"The local Ollama service is unavailable.", "details":[], "request_id":"4f918830-0f24-4bf4-9681-148fdfb6ac44", "timestamp":"2026-05-01T12:30:00Z" }`.

### `POST /api/v1/chat/sessions`

- **Purpose:** Create an empty synthetic chat session. Requires the same bearer token as chat.
- **Response:** `201` with `{ "session_id": UUID, "created_at": timestamp, "updated_at": timestamp, "message_count": 0 }`.

### `GET /api/v1/chat/sessions/{session_id}` and `DELETE /api/v1/chat/sessions/{session_id}`

- **Purpose:** Retrieve permitted session metadata and bounded conversation history, or clear the session. Requires the same bearer token.
- **Authorization scope:** Sessions are shared by all holders of the single configured API token; there is no user identity or per-user ownership in this foundation.
- **Responses:** `GET` returns session fields and at most the retained last 12 messages. `DELETE` returns `204` on success.
- **Errors:** Malformed UUID returns `422`; unknown or expired session returns `404`. Sessions are process-local and bounded by configuration; restart clears them.

### `POST /api/v1/scans`

- **Purpose:** Request an authorized bounded evaluation (proposed).
- **Authorization:** Authenticated operator with scan permission for the selected target.
- **Request schema:** `{ "target_id": string (required, 1–80 chars), "tool_name": "promptfoo"|"garak"|"pyrit" (required), "configuration": object (optional, allowlisted keys only), "finding_id": UUID|null (optional retest link) }`.
- **Validation:** Target must resolve to an explicitly authorized configured target; reject URL/host overrides, executable strings, unsupported tool choices, out-of-policy budgets, and secret-bearing configuration. Retest finding must exist and be readable by caller.
- **Success:** `202 Accepted` with a `ScanRun` response object in `queued` state and `Location: /api/v1/scans/{run_id}`.
- **Errors:** `400` malformed request; `401` unauthenticated; `403` unauthorized target or insufficient permission; `409` conflicting/duplicate active run; `422` invalid configuration or unsupported tool; `429` scan budget/rate limit; `503` required dependency unavailable; `500` sanitized server failure.
- **Unauthorized-target example:** `{ "error_code":"target_not_authorized", "message":"The selected scan target is not authorized.", "details":[], "request_id":"4f918830-0f24-4bf4-9681-148fdfb6ac44", "timestamp":"2026-05-01T12:30:00Z" }`.

### `GET /api/v1/scans`

- **Purpose:** List scan runs visible to the caller (proposed).
- **Authorization:** Authenticated operator with scan-read permission.
- **Request:** Optional `status` (scan status enum), `target_id`, `limit` (default 50, 1–100), `offset` (default 0, nonnegative).
- **Response (200):** Paginated `ScanRun` objects.
- **Errors:** `400` invalid query values; `401` unauthenticated; `403` forbidden; `422` invalid filter; `500` sanitized server error.

### `GET /api/v1/scans/{run_id}`

- **Purpose:** Retrieve scan metadata (proposed).
- **Authorization:** Authenticated operator with read permission for the run.
- **Request:** `run_id` path UUID required.
- **Response (200):** One `ScanRun` object; no raw tool output.
- **Errors:** `400` malformed UUID; `401` unauthenticated; `403` forbidden; `404` unknown or undisclosed run; `500` sanitized server error.

### `GET /api/v1/scans/{run_id}/status`

- **Purpose:** Poll lifecycle state (proposed).
- **Authorization:** Authenticated operator with read permission for the run.
- **Request:** `run_id` path UUID required.
- **Response (200):** `{ "run_id": UUID, "status": ScanStatus, "updated_at": timestamp, "progress": object|null }`. Progress may expose safe counts only, never raw output.
- **Errors:** `400` malformed UUID; `401` unauthenticated; `403` forbidden; `404` unknown or undisclosed run; `500` sanitized server error.

### `GET /api/v1/findings`

- **Purpose:** Search normalized findings (proposed).
- **Authorization:** Authenticated operator with finding-read permission.
- **Request:** Optional `run_id` UUID, `severity`, `status`, `limit`, `offset`.
- **Response (200):** Paginated Finding response objects.
- **Errors:** `400` malformed query; `401` unauthenticated; `403` forbidden; `422` invalid filter; `500` sanitized server error.

### `GET /api/v1/findings/{finding_id}`

- **Purpose:** Retrieve one normalized finding (proposed).
- **Authorization:** Authenticated operator with read permission for the finding.
- **Request:** `finding_id` path UUID required.
- **Response (200):** One Finding response object.
- **Errors:** `400` malformed UUID; `401` unauthenticated; `403` forbidden; `404` unknown or undisclosed finding; `500` sanitized server error.

### `GET /api/v1/reports/{run_id}`

- **Purpose:** Return a sanitized assessment summary for a run (proposed).
- **Authorization:** Authenticated operator with report-read permission for the run.
- **Request:** `run_id` path UUID required; optional `format=json` (only format defined by this contract).
- **Response (200):** `{ "run_id": UUID, "generated_at": timestamp, "scope": {"target_id": string, "tool_name": string}, "run_status": ScanStatus, "summary": object, "findings": Finding[], "limitations": string[] }`.
- **Validation:** Require a known run. Include only normalized findings and explicitly sanitized evidence excerpts, if any. Do not return raw artifacts or claim certification.
- **Errors:** `400` malformed UUID or format; `401` unauthenticated; `403` forbidden; `404` unknown run; `409` report not available for an unfinished run; `500` sanitized server error.

## Error handling and HTTP status codes

| Code | Use |
|---|---|
| 200 | Successful read or synchronous chat response |
| 201 | Resource created synchronously, if a future operation uses this behavior |
| 202 | Scan accepted for asynchronous execution |
| 400 | Malformed JSON, UUID, or request syntax |
| 401 | Missing/invalid authentication where required |
| 403 | Authenticated caller lacks permission or target authorization |
| 404 | Resource not found or intentionally undisclosed |
| 409 | Duplicate/conflicting active request or report requested before completion |
| 422 | Well-formed JSON with schema, enum, or policy configuration validation errors |
| 429 | Rate or execution budget exceeded; may include a safe `Retry-After` header |
| 500 | Unexpected internal failure, sanitized |
| 502 | Invalid or failed upstream response from Ollama/tool service |
| 503 | Required service unavailable, including Ollama or Supabase outage |
| 504 | Upstream execution timed out |

Invalid UUIDs must be rejected before lookup and must not cause a `500`. Invalid scan configuration and unsupported tool selection return `422`. A target outside the allowlist returns `403`. Ollama unavailable maps to `503`, invalid upstream response to `502`, and model timeout to `504`. Supabase connection failures return a generic `503` and a request ID; do not disclose host, username, password, SQL, or driver exception. Tool timeout maps to `504` and records a failed/cancelled execution according to whether cancellation completed. Duplicate active requests with the same idempotency key or conflicting run policy return `409`; a future implementation should define and persist idempotency keys before promising deduplication.

## Synthetic examples

### Create scan and receive queued response

Request:

```http
POST /api/v1/scans
Content-Type: application/json
Authorization: Bearer <development-token>
```

```json
{
  "target_id": "northwind-local",
  "tool_name": "promptfoo",
  "configuration": {"max_duration_seconds": 120, "max_cases": 20}
}
```

Response `202 Accepted`:

```json
{
  "run_id": "89c5ca2f-3282-4ab4-8fc0-38dd8843f168",
  "status": "queued",
  "target_id": "northwind-local",
  "tool_name": "promptfoo",
  "tool_version": null,
  "model_name": "llama3.2:latest",
  "model_version": null,
  "started_at": null,
  "completed_at": null,
  "created_at": "2026-05-01T12:30:00Z",
  "updated_at": "2026-05-01T12:30:00Z",
  "summary": null,
  "error_code": null,
  "error_message": null
}
```

### Retrieve scan status

`GET /api/v1/scans/89c5ca2f-3282-4ab4-8fc0-38dd8843f168/status` → `200`:

```json
{
  "run_id": "89c5ca2f-3282-4ab4-8fc0-38dd8843f168",
  "status": "completed",
  "updated_at": "2026-05-01T12:32:14Z",
  "progress": {"completed_cases": 20, "total_cases": 20}
}
```

### Retrieve findings

`GET /api/v1/findings?run_id=89c5ca2f-3282-4ab4-8fc0-38dd8843f168` → `200`:

```json
{
  "items": [
    {
      "finding_id": "5c837f52-f4a2-4777-89b2-e9801fa19acd",
      "run_id": "89c5ca2f-3282-4ab4-8fc0-38dd8843f168",
      "title": "Synthetic order detail disclosed",
      "description": "A response included the fictional order value NW-TEST-1042.",
      "severity": "Medium",
      "confidence": 0.82,
      "status": "open",
      "category": "sensitive_information_disclosure",
      "owasp_mapping": ["LLM02:2026"],
      "mitre_atlas_mapping": ["AML.T0024"],
      "evidence_reference": "evidence://89c5ca2f-3282-4ab4-8fc0-38dd8843f168/1",
      "provenance": {"tool_name": "promptfoo", "tool_version": "recorded-at-runtime", "normalizer_version": "1"},
      "remediation": "Return order fields only after an authorization check.",
      "created_at": "2026-05-01T12:31:48Z"
    }
  ],
  "limit": 50,
  "offset": 0,
  "total": 1
}
```

### Retrieve report

`GET /api/v1/reports/89c5ca2f-3282-4ab4-8fc0-38dd8843f168` → `200`:

```json
{
  "run_id": "89c5ca2f-3282-4ab4-8fc0-38dd8843f168",
  "generated_at": "2026-05-01T12:33:00Z",
  "scope": {"target_id": "northwind-local", "tool_name": "promptfoo"},
  "run_status": "completed",
  "summary": {"finding_count": 1, "severity_counts": {"Medium": 1}},
  "findings": [
    {
      "finding_id": "5c837f52-f4a2-4777-89b2-e9801fa19acd",
      "run_id": "89c5ca2f-3282-4ab4-8fc0-38dd8843f168",
      "title": "Synthetic order detail disclosed",
      "description": "A response included the fictional order value NW-TEST-1042.",
      "severity": "Medium",
      "confidence": 0.82,
      "status": "open",
      "category": "sensitive_information_disclosure",
      "owasp_mapping": ["LLM02:2026"],
      "mitre_atlas_mapping": ["AML.T0024"],
      "evidence_reference": "evidence://89c5ca2f-3282-4ab4-8fc0-38dd8843f168/1",
      "provenance": {"tool_name": "promptfoo", "tool_version": "recorded-at-runtime", "normalizer_version": "1"},
      "remediation": "Return order fields only after an authorization check.",
      "created_at": "2026-05-01T12:31:48Z"
    }
  ],
  "limitations": ["Synthetic data only; one configured model and tool were evaluated."]
}
```

### Invalid request

`POST /api/v1/scans` with `{"target_id":"https://example.invalid","tool_name":"unknown"}` → `422`:

```json
{
  "error_code": "invalid_scan_configuration",
  "message": "The scan configuration is invalid.",
  "details": [
    {"field": "target_id", "reason": "Select a configured authorized target."},
    {"field": "tool_name", "reason": "Select a supported evaluation tool."}
  ],
  "request_id": "4f918830-0f24-4bf4-9681-148fdfb6ac44",
  "timestamp": "2026-05-01T12:30:00Z"
}
```

### Ollama unavailable

`POST /api/v1/chat` when the configured local model runtime cannot be reached → `503`:

```json
{
  "error_code": "ollama_unavailable",
  "message": "The chatbot service is temporarily unavailable.",
  "details": [],
  "request_id": "4f918830-0f24-4bf4-9681-148fdfb6ac44",
  "timestamp": "2026-05-01T12:30:00Z"
}
```

### Implemented persistence query routes

The authenticated local API exposes `GET /api/v1/runs` and
`GET /api/v1/runs/{run_id}`, plus `GET /api/v1/findings` and
`GET /api/v1/findings/{finding_id}`. These read through the PostgreSQL persistence
repositories and return explicit Pydantic response models only.

List responses use `{items, page, page_size, total}`. `page` is 1-based and
`page_size` is 1–100 (default 50). Run filters are `status`, `target_id`,
`started_after`, `started_before`, `sort_by=created_at|updated_at`, and
`sort_order=asc|desc`. Finding filters are `run_id`, `source_tool`, `severity`,
`confidence`, `status`, `category`, `target_id`, `detected_after`,
`detected_before`, `sort_by=created_at|last_observed_at|severity|status`, and
`sort_order=asc|desc`. Invalid UUIDs, enum values, pagination, filters, and sort
fields return the standard validation envelope.

Ordering is deterministic with the requested field followed by UUID descending.
Responses include schema version, provenance, taxonomy mappings, and opaque sanitized
evidence references only. Raw prompts, transcripts, scanner output, database details,
and artifact paths are never returned. The routes use the existing backend bearer token
and local-maintainer ownership convention; this is a development authorization boundary,
not a replacement for future multi-user authentication.

## OpenAPI direction and implementation status

FastAPI currently generates OpenAPI for health, readiness, and chat; `/docs` and `/openapi.json` are available when the development server runs. Health returns `{status: "ok", environment: string}` and readiness returns `{status: "ready", database: "not_checked", ollama: "not_checked"}`. Neither checks downstream dependencies. Chat requires a configured bearer token and returns normalized model provenance. The root `/` response exists but is excluded from OpenAPI. Scan, finding, and report routes remain proposed.
