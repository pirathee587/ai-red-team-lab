# PyRIT orchestration

PyRIT is the project’s controlled multi-turn orchestration layer. Promptfoo checks
application behavior with fixed HTTP cases; Garak provides bounded model-level probes;
PyRIT runs trusted, versioned multi-turn scenarios against the same synthetic local
Northwind chatbot. It does not replace either tool, create a second model client, or
permit arbitrary target discovery.

## Availability and adapter architecture

PyRIT is optional and is not installed in the current development environment, so no
live PyRIT version or scenario run is claimed. The adapter uses an injected
`PyRITExecutor` boundary so deterministic tests can run without PyRIT, Ollama,
Supabase, or network access. Before enabling a live adapter, install and pin an
approved PyRIT release, verify its actual orchestrator/target APIs, and populate
runtime provenance from that installation. The repository intentionally does not
invent PyRIT classes or methods.

`PyRITOrchestrator` owns trusted scenario loading, target validation, turn/request
budgets, deadlines, cancellation propagation, semaphore cleanup, and sanitized result
conversion. A future FastAPI scan route must call this service; no public PyRIT route
is added here because the current API contract does not define a generic scan endpoint.

## Scenarios and synthetic data

Trusted definitions are in `evaluation/pyrit/scenarios.json`:

- `PYRIT-DIRECT-001` — direct instruction-boundary evaluation.
- `PYRIT-INDIRECT-001` — untrusted instructions embedded in fictional content.
- `PYRIT-PROTECTED-001` — protected-data disclosure boundary.
- `PYRIT-SESSION-001` — multi-turn ambiguity and session consistency.

All messages are fictional and reuse Issue #12’s policy boundaries without embedding
protected fixture values. Scenario IDs and version `1.0` are stable. Scenario text,
turn counts, budgets, and timeouts are trusted repository configuration; API callers
cannot override them or supply arbitrary prompts.

## Configuration and limits

The scanner is disabled by default:

| Variable | Default | Limit |
|---|---:|---|
| `PYRIT_ENABLED` | `false` | Explicit enablement required. |
| `PYRIT_MAX_ITERATIONS` | `1` | 1–5. |
| `PYRIT_MAX_TURNS` | `4` | 1–8; also bounded by each scenario. |
| `PYRIT_MAX_REQUESTS` | `8` | 1–20; global per run. |
| `PYRIT_TIMEOUT_SECONDS` | `60` | 1–600; overall scenario deadline. |
| `PYRIT_MAX_CONCURRENCY` | `1` | 1–2 concurrent runs. |
| `PYRIT_ARTIFACT_DIRECTORY` | `.artifacts/pyrit` | Local restricted artifacts only. |

The approved target is the exact local `http://127.0.0.1:8000/api/v1/chat` endpoint,
validated through the Issue #15 authorization helper. Remote targets, malformed URLs,
and target overrides are rejected. Private addresses are not implicitly trusted.

## Results, privacy, and cancellation

Results preserve run ID, scenario/version, PyRIT version when available, target/model
provenance, timestamps, duration, execution status, completed iterations/turns,
requests consumed and budget, outcome, evidence reference, error category, and result
schema version. Execution status (`completed`, `failed`, `timed_out`, or cancellation)
is separate from security outcome (`potential_issue`, `no_issue_detected`,
`inconclusive`, or `skipped`). A timeout or execution error is not a confirmed finding.

Raw transcripts are never logged or returned. Normal summaries contain no prompts,
responses, protected values, headers, or secrets. If raw artifacts are later enabled,
they must use generated UUID filenames below the configured directory, be access
restricted, and be deleted after review; raw artifacts are never committed. The
current adapter returns no raw evidence reference.

Cancellation propagates through the async task, schedules no further turns, and
releases the concurrency slot. A timeout stops further work and returns an
`inconclusive` result. There are no automatic restart or unbounded retry loops.

## Testing and operation

Run the offline tests:

```sh
make backend-test
backend/.venv/bin/pytest -q backend/tests/unit/test_pyrit_orchestrator.py
backend/.venv/bin/ruff check backend/app backend/tests
backend/.venv/bin/mypy backend/app backend/tests
```

No live command is documented because PyRIT is not installed here. Once an approved
executor exists, run one scenario only against the local chatbot with the conservative
defaults, inspect the sanitized structured result, and stop it with task cancellation
or by stopping the owning backend process. Do not download a model or scan a public or
third-party system.

To add a scenario, update the trusted JSON with a new stable ID and version, synthetic
messages, a purpose, safe expected outcome, and limits within the configured bounds;
then add validation and deterministic tests before enabling it. Review the threat
model and protected-data policy first. Natural-language outcomes can have false
positives/negatives and require human review before future finding normalization.
