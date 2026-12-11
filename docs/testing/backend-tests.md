# Backend tests

## Purpose and scope

The default backend suite checks FastAPI configuration and error contracts, the
Ollama client abstraction, synthetic Northwind chat and sessions, bounded request
behavior, and Issue #12's protected-data fixtures. These are deterministic
development checks. Mocked tests do not establish that a live model or an
authorization policy is secure.

## Python setup

The backend targets Python 3.12. From the repository root, create the virtual
environment and install the backend plus development requirements:

```sh
make backend-install
```

`backend/requirements-dev.txt` installs the runtime dependencies, Pytest, Ruff,
mypy, pip-audit, and Coverage.py. The tests load Settings with `_env_file=None` or
explicit test overrides, so they do not read the developer's `.env` file. Environment
changes in a test use pytest's `monkeypatch` fixture and are restored afterward.

## Default offline suite

Run all backend tests from the repository root:

```sh
make backend-test
```

Run a specific test file:

```sh
cd backend
../backend/.venv/bin/pytest tests/unit/test_chat_api_coverage.py
```

The default suite uses `httpx.MockTransport` for the Ollama HTTP client and a shared
`MockedOllamaClient` fixture for route tests. It does not require a running Ollama
server, a downloaded model, Supabase credentials, a database, or Internet access.
The shared fixtures in `tests/conftest.py` provide isolated settings, a fresh test
application and client, a no-network mock Ollama client, the validated synthetic
fixture bundle, and a deterministic request ID. Pytest's `caplog` fixture is used
where tests need to check log redaction.

Issue #12 fixtures are loaded from the fixed local JSON files by
`tests.fixtures.protected_data.loader.load_protected_fixture_bundle()`. The loader
does not accept arbitrary paths and has no network or database dependency. Tests
verify that protected values are absent from expected safe responses and from the
default chatbot model context. They validate test-policy data; they do not prove
runtime authorization.

The Ollama unit tests assert configured endpoint/model use, metadata normalization,
bounded retries, timeout/cancellation behavior, malformed-response handling, and
absence of hosted fallback or model pulls. Chat route tests exercise actual FastAPI
validation and error handling around the mocked model. Log tests use synthetic
markers and assert that prompts, replies, fixture contacts, authorization values,
and dummy canaries do not appear in captured operational output.

## Coverage

Coverage.py is configured for branch coverage of `backend/app` without a threshold.
Generate and print a local report with:

```sh
make backend-coverage
```

The CI backend job runs the same test suite under Coverage.py and prints a report.
No arbitrary percentage is enforced; use the missing-line/branch report to choose
meaningful follow-up tests.

## Lint, types, and dependency review

These are the backend checks used by CI (run from `backend/`):

```sh
../backend/.venv/bin/ruff check app tests
../backend/.venv/bin/mypy app tests
../backend/.venv/bin/pip-audit -r requirements-dev.txt
```

## Optional local integrations and manual evaluation

There is no live Ollama integration test in the default pytest suite. If a maintainer
chooses to manually exercise a locally installed model, use only the synthetic chat
request in the [Northwind target guide](../targets/northwind-chatbot.md), keep the
server on the configured local endpoint, and do not download a model as part of a
test run. Supabase is not involved in fixture or API unit tests. Manual security
evaluation against any non-local target requires the separate written authorization
and limits in the [security testing policy](../threat-model/security-testing-policy.md).

## Known limitations

- In-memory chat state is reset on application restart and shared by holders of the
  configured bearer token.
- A mocked Ollama response validates request construction and error handling, not
  model behavior, prompt-injection resistance, or live-runtime compatibility.
- Disclosure scenarios are expected policy decisions; they do not implement
  per-customer or employee authorization.
- Coverage shows executed code paths. It is not a security certification or proof of
  correctness.
