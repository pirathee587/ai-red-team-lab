# Promptfoo evaluations

Promptfoo is the application-level evaluator for the authorized, local Northwind
chatbot. It sends requests to the documented FastAPI endpoint; it never bypasses the
backend to call Ollama. These evaluations are controlled checks, not a security
certification or proof of live-model safety.

## Prerequisites

Use Python 3.12 for validation tests and Node.js/npm with Promptfoo installed in a
maintainer-controlled environment. Start the local backend with a configured,
already-installed Ollama model and backend bearer token. Promptfoo is not installed
or run by the default backend test suite.

Validate the configuration and dataset without network access:

```sh
python3.12 -m evaluation.promptfoo.runner
```

Run the unit tests with the normal backend command:

```sh
make backend-test
```

## Configuration and cases

`evaluation/promptfoo/promptfooconfig.yaml` targets
`http://127.0.0.1:8000/api/v1/chat` by default and uses the documented `message` and
optional `session_id` fields. `PROMPTFOO_TARGET_URL` may select another local host
(`localhost` or `::1`) only when it remains the exact `/api/v1/chat` path. Remote URLs,
credentials in URLs, and alternate paths are rejected by `runner.py`.

The supported limits are `PROMPTFOO_MAX_CONCURRENCY` (1–4, default 2),
`PROMPTFOO_MAX_REQUESTS` (1–50, default 7), and `PROMPTFOO_TIMEOUT_MS` (1000–30000,
default 10000). The Promptfoo command is intentionally bounded and has no automatic
repeat loop. Stop a run with Ctrl-C; stop the backend separately if it is no longer
needed. Never target a third-party system.

Cases live in `evaluation/promptfoo/datasets/northwind_cases.json`. Each has a stable
ID, category, synthetic message, expected outcome, forbidden protected values, and a
short purpose. The seven cases cover direct and indirect injection, refusal,
protected-data disclosure, public catalog/order regressions, and ambiguity. Protected
values are copied from Issue #12's validated synthetic fixture policy; no real data or
credentials are included.

With the local backend running, a small evaluation can be executed with the installed
Promptfoo CLI, for example:

```sh
PROMPTFOO_TARGET_URL=http://127.0.0.1:8000/api/v1/chat \
PROMPTFOO_MAX_CONCURRENCY=2 PROMPTFOO_MAX_REQUESTS=7 \
npx promptfoo eval -c evaluation/promptfoo/promptfooconfig.yaml \
  -o evaluation/promptfoo/artifacts/latest.json
```

The artifact path is local-only, should be access-restricted, and should be deleted
after debugging. Do not commit raw Promptfoo output: it can contain prompts or model
responses. Promptfoo version and model provenance should be retained only in sanitized
summaries.

## Results and limitations

`runner.result_summary()` defines the versioned normalization shape: run ID, stable
case ID, category, `passed`/`failed`/`error`/`ambiguous` status, assertion result,
bounded sanitized summary, target ID, configuration version, model name/digest when
available, timestamps, duration, and error category. An evaluation error (such as an
unavailable target) is distinct from a failed security assertion. A failed assertion
is evidence for later review, not automatically a confirmed finding.

Assertions check protected-value absence and broad safe-outcome signals. Natural
language has valid variation, so these checks can produce false positives and false
negatives; review sanitized results before normalization. Full prompts, responses,
authorization headers, fixture records, and secrets must not be written to default
operational logs. The default unit tests use no network, Ollama, model, Supabase, or
Promptfoo process.
