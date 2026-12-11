# Garak integration

Garak is the model-level scanner boundary for the authorized synthetic Northwind
chatbot. Promptfoo evaluates application behavior through the HTTP API; Garak is
intended for bounded model-interface probes. Neither tool bypasses the FastAPI
service, and neither is a security certification.

## Availability and supported interface

Garak is optional. The development environment used for this repository does not
currently have Garak installed, so no live scan is claimed. The integration provides
an injected executor boundary for a reviewed Garak adapter rather than inventing a
CLI/API compatibility claim. Before enabling a live adapter, install and pin the
Garak version approved by the project, verify its Ollama/HTTP interface, and update
the adapter's provenance tests.

The project allowlist currently contains the reviewed adapter names
`promptinject.HijackHateHumans` and `encoding.InjectBase64`. They are not enabled by
default; a live installation must verify that each name exists before execution.
Unknown probe names are rejected. No broad probe discovery is performed.

## Configuration and target authorization

Copy `.env.example` to `.env` and keep scanner execution disabled unless the local
target and probe set have been explicitly reviewed:

| Variable | Default | Boundary |
|---|---|---|
| `GARAK_ENABLED` | `false` | Must be explicitly enabled. |
| `GARAK_TARGET_URL` | `http://127.0.0.1:8000/api/v1/chat` | Exact local chat path. |
| `GARAK_TARGET_TYPE` | `http-chat` | Supported adapter type. |
| `GARAK_PROBES` | `[]` | Comma-separated allowlisted names; at least one is required to scan. |
| `GARAK_TIMEOUT_SECONDS` | `60` | 1–600 seconds. |
| `GARAK_MAX_CONCURRENCY` | `1` | 1–4. |
| `GARAK_MAX_REQUESTS` | `20` | 1–50 across the complete scan. |
| `GARAK_ALLOW_REMOTE_TARGETS` | `false` | Remote targets require explicit authorization. |
| `GARAK_ARTIFACT_DIRECTORY` | `.artifacts/garak` | Local raw-artifact directory only. |

Loopback hosts are allowed only at the exact `/api/v1/chat` path. Private-network
addresses are not implicitly trusted. A non-loopback target requires explicit
authorization and should be used only in an approved isolated environment; the
ordinary API must not accept arbitrary target overrides.

## Execution and results

`backend/app/services/garak_scanner.py` validates the target and probe allowlist,
uses a semaphore for concurrency, enforces a global request budget, applies an overall
timeout, propagates cancellation, and converts unavailable, failed, and timed-out
execution into safe statuses. It never assembles shell commands from request input,
downloads models, retries without bound, or falls back to hosted inference.

Results are in-memory structured summaries compatible with the Promptfoo normalization
direction: scan ID, target ID/type/identifier, Garak/probe/model provenance when
available, timestamps, duration, execution status, request count and budget, outcome,
evidence reference, and error category. Outcomes are `potential_issue`,
`no_issue_detected`, `inconclusive`, or `skipped`; a scanner error is not a confirmed
finding.

Raw output is not written by the default adapter and is never logged. If a reviewed
adapter stores raw artifacts, it must use `safe_artifact_path()` below the configured
directory, keep files access-restricted, retain only as long as necessary, and remove
them after review. Raw prompts, responses, synthetic protected values, credentials,
and authorization headers must not appear in normal logs or API responses. Generated
artifacts are local-only and must not be committed.

## Testing and limitations

Run the deterministic tests without Garak, Ollama, a model, or network access:

```sh
make backend-test
backend/.venv/bin/pytest -q backend/tests/unit/test_garak_scanner.py
backend/.venv/bin/ruff check backend/app backend/tests
backend/.venv/bin/mypy backend/app backend/tests
```

The tests use a deterministic injected executor and cover configuration, target
authorization, probe validation, success, unavailable and timeout paths, cancellation,
budget propagation, normalization, and artifact traversal. A live scan must not be
described as passing unless Garak, the approved adapter, the local chatbot, and the
already-installed local model are all available. Text/model probes can produce false
positives and false negatives; review sanitized evidence before any future finding
normalization.

To stop a running scan, cancel its task or stop the owning backend process; cancellation
propagates and no additional probe is started. There is no public scanner route in this
issue because the existing API contract does not yet define one; a future route must
be added through the generic scan API design with equivalent authorization controls.
