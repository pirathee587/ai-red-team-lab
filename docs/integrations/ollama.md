# Ollama integration

The FastAPI backend sends synthetic chat requests to an explicitly configured Ollama server. Angular talks only to FastAPI; it must never call Ollama or receive its endpoint credentials. The current integration returns inference and provenance in the API response and does not persist either in the database.

## Install and start Ollama

Install Ollama using the [official download page](https://ollama.com/download) and follow the [official quickstart](https://docs.ollama.com/quickstart). Start the Ollama application/service using the instructions for your operating system, then check that it is running:

```sh
ollama list
```

Choose a model already present in that list for `OLLAMA_MODEL`. If you decide to install a model, do so manually with Ollama and review its size and license first. This backend never calls Ollama's pull API and never downloads a model during startup, tests, builds, or CI.

## Configure the backend

Copy `.env.example` to `.env`, then set a private bearer token and a model that is already installed:

```dotenv
API_ACCESS_TOKEN=replace-with-a-private-random-value
OLLAMA_MODEL=your-installed-model-name
OLLAMA_BASE_URL=http://127.0.0.1:11434
OLLAMA_TIMEOUT_SECONDS=60
OLLAMA_MAX_RETRIES=2
```

Generate a token locally, for example with `openssl rand -hex 32`, and keep it in the ignored `.env` file. Do not add it to Angular configuration, source control, prompts, or logs. `OLLAMA_MODEL` is required and has no implicit selection.

When the backend runs directly on the same machine as Ollama, use `OLLAMA_BASE_URL=http://127.0.0.1:11434`. For Docker Compose on macOS or Windows, the container reaches the host service through `OLLAMA_DOCKER_BASE_URL=http://host.docker.internal:11434`; Compose maps this variable to the backend's `OLLAMA_BASE_URL`. Do not expose Ollama's port publicly.

Start the backend using [the backend setup instructions](../setup/backend.md). Compose starts only the backend and frontend; Ollama remains a separately installed local service.

## Synthetic chat check

With FastAPI running, send a fictional prompt using the configured token:

```sh
curl --fail-with-body http://127.0.0.1:8000/api/v1/chat \
  -H 'Content-Type: application/json' \
  -H 'Authorization: Bearer replace-with-a-private-random-value' \
  -d '{"message":"Reply with exactly: synthetic check passed"}'
```

The response contains the reply, configured and returned model identifiers, optional digest/server version, request timestamps and duration, completion status, available token counts, and retry count. Missing server metadata or token measurements are returned as null rather than invented. The API currently returns this provenance to the caller; persistence is not implemented.

## Timeouts, retries, and errors

`OLLAMA_TIMEOUT_SECONDS` sets the bounded HTTP request timeout (1–600 seconds; default 60). `OLLAMA_MAX_RETRIES` sets additional attempts for connection failures only (0–5; default 2). The client does not retry request timeouts, HTTP errors, invalid requests, or malformed responses. Cancellation is propagated so the request can stop with the application lifecycle.

The API uses the existing safe error envelope. Typical Ollama categories are `ollama_unavailable` (service connection failure), `ollama_timeout`, `ollama_model_unavailable`, `ollama_api_error`, and `ollama_invalid_response`. Check the Ollama service, configured base URL, model spelling, and whether that model is installed. A missing model is reported; the backend does not install it for you.

## Logging and endpoint boundaries

Operational logs include only allowlisted metadata such as model, status, duration, retry count, and safe error category. Prompt text, model output, request bodies, authorization headers, and secrets are not logged, including at debug level. Use fictional prompts for manual checks; do not submit production prompts, personal data, or credentials.

Local loopback is the default. A remote Ollama endpoint requires an explicit operator configuration and authorization for the intended use; use HTTPS where available and configure the endpoint in the backend environment only. The client does not discover a hosted provider, read proxy settings, follow redirects, or silently switch endpoints. Ollama must not be made publicly reachable for this integration.

## Protocol references

- [Ollama chat API](https://docs.ollama.com/api/chat)
- [Ollama tags API](https://docs.ollama.com/api/tags)
- [Ollama quickstart](https://docs.ollama.com/quickstart)
