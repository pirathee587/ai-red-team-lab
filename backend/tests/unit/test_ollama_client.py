import asyncio
import json
import logging
from uuid import UUID

import httpx
import pytest
from httpx import ASGITransport, AsyncClient

from app.core.config import Settings, SettingsConfigurationError, load_settings
from app.main import create_app
from app.services.ollama_client import OllamaClient, OllamaClientError

PROMPT_MARKER = "SYNTHETIC_PROMPT_MARKER"
RESPONSE_MARKER = "SYNTHETIC_RESPONSE_MARKER"


def settings(**overrides: object) -> Settings:
    values: dict[str, object] = {
        "app_env": "test",
        "ollama_model": "synthetic-model:latest",
        "api_access_token": "synthetic-api-token",
    }
    values.update(overrides)
    return load_settings(_env_file=None, **values)


def completion_payload(**overrides: object) -> dict[str, object]:
    payload: dict[str, object] = {
        "model": "synthetic-model:latest",
        "created_at": "2026-12-10T12:00:00Z",
        "message": {"role": "assistant", "content": RESPONSE_MARKER},
        "done": True,
        "prompt_eval_count": 7,
        "eval_count": 11,
    }
    payload.update(overrides)
    return payload


def mock_client(config: Settings, handler) -> tuple[OllamaClient, AsyncClient]:
    transport = httpx.MockTransport(handler)
    http_client = AsyncClient(
        base_url=config.ollama_base_url,
        timeout=httpx.Timeout(config.ollama_timeout_seconds),
        transport=transport,
        trust_env=False,
    )
    return OllamaClient(config, http_client=http_client), http_client


async def metadata_response(request: httpx.Request) -> httpx.Response:
    if request.url.path == "/api/version":
        return httpx.Response(200, json={"version": "0.5.synthetic"}, request=request)
    if request.url.path == "/api/tags":
        return httpx.Response(
            200,
            json={
                "models": [{"name": "synthetic-model:latest", "digest": "sha256:synthetic-digest"}]
            },
            request=request,
        )
    return httpx.Response(404, request=request)


@pytest.mark.anyio
async def test_success_normalizes_model_provenance_and_uses_configured_endpoint() -> None:
    calls: list[httpx.Request] = []
    config = settings(ollama_base_url="http://127.0.0.9:11434")

    async def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        if request.url.path == "/api/chat":
            body = json.loads(request.content)
            assert body["model"] == "synthetic-model:latest"
            assert body["stream"] is False
            return httpx.Response(200, json=completion_payload(), request=request)
        return await metadata_response(request)

    client, http_client = mock_client(config, handler)
    async with http_client:
        result = await client.generate(PROMPT_MARKER)

    assert result.content == RESPONSE_MARKER
    assert result.provenance.configured_model_name == "synthetic-model:latest"
    assert result.provenance.returned_model_name == "synthetic-model:latest"
    assert result.provenance.model_digest == "sha256:synthetic-digest"
    assert result.provenance.ollama_server_version == "0.5.synthetic"
    assert result.provenance.prompt_tokens == 7
    assert result.provenance.completion_tokens == 11
    assert result.provenance.completion_status == "completed"
    assert result.provenance.started_at <= result.provenance.completed_at
    assert result.provenance.duration_ms >= 0
    assert calls and all(request.url.host == "127.0.0.9" for request in calls)


@pytest.mark.anyio
async def test_success_tolerates_missing_optional_upstream_metadata() -> None:
    calls: list[str] = []
    config = settings()

    async def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request.url.path)
        if request.url.path == "/api/chat":
            return httpx.Response(200, json=completion_payload(), request=request)
        if request.url.path == "/api/version":
            return httpx.Response(404, json={"error": "metadata disabled"}, request=request)
        if request.url.path == "/api/tags":
            return httpx.Response(200, json={"unexpected": []}, request=request)
        return httpx.Response(404, request=request)

    client, http_client = mock_client(config, handler)
    async with http_client:
        result = await client.generate(PROMPT_MARKER)

    assert result.content == RESPONSE_MARKER
    assert result.provenance.ollama_server_version is None
    assert result.provenance.model_digest is None
    assert calls == ["/api/chat", "/api/version", "/api/tags"]


@pytest.mark.anyio
async def test_connection_failure_retries_only_up_to_configured_limit() -> None:
    attempts = 0
    config = settings(ollama_max_retries=2)

    async def handler(request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        raise httpx.ConnectError("synthetic connection refusal", request=request)

    client, http_client = mock_client(config, handler)
    async with http_client:
        with pytest.raises(OllamaClientError) as raised:
            await client.generate(PROMPT_MARKER)

    assert raised.value.error_code == "ollama_unavailable"
    assert raised.value.status_code == 503
    assert attempts == 3
    assert "synthetic connection refusal" not in raised.value.message


@pytest.mark.anyio
async def test_timeout_returns_504_without_retry() -> None:
    attempts = 0
    config = settings(ollama_max_retries=4)

    async def handler(request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        raise httpx.ReadTimeout("synthetic timeout", request=request)

    client, http_client = mock_client(config, handler)
    async with http_client:
        with pytest.raises(OllamaClientError) as raised:
            await client.generate(PROMPT_MARKER)

    assert raised.value.error_code == "ollama_timeout"
    assert raised.value.status_code == 504
    assert attempts == 1


@pytest.mark.anyio
async def test_cancelled_inference_propagates_without_retry() -> None:
    attempts = 0
    event = asyncio.Event()
    config = settings(ollama_max_retries=3)

    async def handler(request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        await event.wait()
        return httpx.Response(200, json=completion_payload(), request=request)

    client, http_client = mock_client(config, handler)
    async with http_client:
        task = asyncio.create_task(client.generate(PROMPT_MARKER))
        await asyncio.sleep(0.01)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

    assert attempts == 1


@pytest.mark.anyio
async def test_transient_connect_timeout_retries_but_counts_retry() -> None:
    attempts = 0
    config = settings(ollama_max_retries=1)

    async def handler(request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        if request.url.path == "/api/chat":
            attempts += 1
            if attempts == 1:
                raise httpx.ConnectTimeout("synthetic connect timeout", request=request)
            return httpx.Response(200, json=completion_payload(), request=request)
        return await metadata_response(request)

    client, http_client = mock_client(config, handler)
    async with http_client:
        result = await client.generate(PROMPT_MARKER)

    assert attempts == 2
    assert result.provenance.retry_count == 1


@pytest.mark.anyio
async def test_http_api_error_is_not_retried() -> None:
    attempts = 0

    async def handler(request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        return httpx.Response(400, json={"error": "invalid request"}, request=request)

    client, http_client = mock_client(settings(ollama_max_retries=4), handler)
    async with http_client:
        with pytest.raises(OllamaClientError) as raised:
            await client.generate(PROMPT_MARKER)

    assert raised.value.error_code == "ollama_api_error"
    assert raised.value.status_code == 502
    assert attempts == 1


@pytest.mark.anyio
async def test_model_unavailable_is_actionable_and_never_downloaded() -> None:
    paths: list[str] = []

    async def handler(request: httpx.Request) -> httpx.Response:
        paths.append(request.url.path)
        return httpx.Response(
            404,
            json={"error": "model synthetic-model:latest not found"},
            request=request,
        )

    client, http_client = mock_client(settings(), handler)
    async with http_client:
        with pytest.raises(OllamaClientError) as raised:
            await client.generate(PROMPT_MARKER)

    assert raised.value.error_code == "ollama_model_unavailable"
    assert "Install it manually" in raised.value.message
    assert paths == ["/api/chat"]
    assert "/api/pull" not in paths


@pytest.mark.anyio
@pytest.mark.parametrize(
    "body",
    [b"not-json", b'{"message": {"content": 5}, "done": true}', b'{"message": {"content": "x"}}'],
)
async def test_malformed_responses_are_safe_and_not_retried(body: bytes) -> None:
    attempts = 0

    async def handler(request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        return httpx.Response(200, content=body, request=request)

    client, http_client = mock_client(settings(ollama_max_retries=3), handler)
    async with http_client:
        with pytest.raises(OllamaClientError) as raised:
            await client.generate(PROMPT_MARKER)

    assert raised.value.error_code == "ollama_invalid_response"
    assert raised.value.status_code == 502
    assert attempts == 1


@pytest.mark.anyio
async def test_chat_endpoint_uses_contract_auth_and_returns_provenance() -> None:
    config = settings()

    async def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/chat":
            return httpx.Response(200, json=completion_payload(), request=request)
        return await metadata_response(request)

    client, http_client = mock_client(config, handler)
    application = create_app(config)
    application.state.ollama_client = client
    async with (
        http_client,
        AsyncClient(
            transport=ASGITransport(app=application, raise_app_exceptions=False),
            base_url="http://test",
        ) as api,
    ):
        response = await api.post(
            "/api/v1/chat",
            headers={"Authorization": "Bearer synthetic-api-token"},
            json={"message": PROMPT_MARKER},
        )

    assert response.status_code == 200
    body = response.json()
    UUID(body["session_id"])
    UUID(body["request_id"])
    assert body["reply"] == RESPONSE_MARKER
    assert body["provenance"]["model_digest"] == "sha256:synthetic-digest"
    assert response.headers["x-request-id"]


@pytest.mark.anyio
async def test_chat_endpoint_requires_configured_bearer_token() -> None:
    config = settings(api_access_token=None)
    application = create_app(config)
    async with AsyncClient(
        transport=ASGITransport(app=application, raise_app_exceptions=False),
        base_url="http://test",
    ) as api:
        response = await api.post("/api/v1/chat", json={"message": PROMPT_MARKER})

    assert response.status_code == 503
    assert response.json()["error_code"] == "http_error"
    assert "synthetic-api-token" not in response.text


@pytest.mark.anyio
async def test_chat_endpoint_rejects_invalid_token_before_model_request() -> None:
    application = create_app(settings())
    async with AsyncClient(
        transport=ASGITransport(app=application, raise_app_exceptions=False),
        base_url="http://test",
    ) as api:
        response = await api.post(
            "/api/v1/chat",
            headers={"Authorization": "Bearer wrong-token"},
            json={"message": PROMPT_MARKER},
        )

    assert response.status_code == 401
    assert response.json()["error_code"] == "http_error"
    assert "wrong-token" not in response.text


@pytest.mark.anyio
async def test_chat_endpoint_maps_ollama_errors_to_contract_envelope() -> None:
    class FailedClient:
        async def generate(self, prompt: str, **kwargs):
            raise OllamaClientError("ollama_timeout", "The Ollama request timed out.", 504)

    application = create_app(settings())
    application.state.ollama_client = FailedClient()
    async with AsyncClient(
        transport=ASGITransport(app=application, raise_app_exceptions=False),
        base_url="http://test",
    ) as api:
        response = await api.post(
            "/api/v1/chat",
            headers={"Authorization": "Bearer synthetic-api-token"},
            json={"message": PROMPT_MARKER},
        )

    assert response.status_code == 504
    assert response.json()["error_code"] == "ollama_timeout"
    assert response.json()["request_id"] == response.headers["x-request-id"]
    assert PROMPT_MARKER not in response.text


@pytest.mark.anyio
async def test_chat_malformed_json_returns_sanitized_400() -> None:
    application = create_app(settings())
    async with AsyncClient(
        transport=ASGITransport(app=application, raise_app_exceptions=False),
        base_url="http://test",
    ) as api:
        response = await api.post(
            "/api/v1/chat",
            headers={
                "Authorization": "Bearer synthetic-api-token",
                "Content-Type": "application/json",
            },
            content=b"{not-json",
        )

    assert response.status_code == 400
    assert response.json()["error_code"] == "invalid_request"
    assert response.json()["request_id"] == response.headers["x-request-id"]
    assert "not-json" not in response.text


@pytest.mark.anyio
async def test_operational_logs_never_contain_prompt_or_response(caplog) -> None:
    config = settings()

    async def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/chat":
            return httpx.Response(200, json=completion_payload(), request=request)
        return await metadata_response(request)

    client, http_client = mock_client(config, handler)
    with caplog.at_level(logging.INFO, logger="app.services.ollama_client"):
        async with http_client:
            await client.generate(PROMPT_MARKER)

    assert PROMPT_MARKER not in caplog.text
    assert RESPONSE_MARKER not in caplog.text
    assert any(
        getattr(record, "model", None) == "synthetic-model:latest" for record in caplog.records
    )


def test_ollama_configuration_rejects_invalid_url_timeouts_and_retries() -> None:
    for overrides in (
        {"ollama_base_url": "file:///tmp/ollama"},
        {"ollama_base_url": "http://user:password@127.0.0.1:11434"},
        {"ollama_base_url": "http://127.0.0.1:invalid"},
        {"ollama_base_url": "http://:11434"},
        {"ollama_base_url": "http://bad host:11434"},
        {"ollama_timeout_seconds": 0},
        {"ollama_max_retries": 6},
        {"ollama_model": "  "},
    ):
        with pytest.raises(SettingsConfigurationError):
            settings(**overrides)


@pytest.mark.anyio
async def test_no_hosted_fallback_or_pull_endpoint_is_used() -> None:
    seen: list[httpx.Request] = []
    config = settings()

    async def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        if request.url.path == "/api/chat":
            return httpx.Response(200, json=completion_payload(), request=request)
        return await metadata_response(request)

    client, http_client = mock_client(config, handler)
    async with http_client:
        await client.generate(PROMPT_MARKER)

    assert {request.url.host for request in seen} == {"127.0.0.1"}
    assert all(request.url.path != "/api/pull" for request in seen)
    assert all(request.method in {"GET", "POST"} for request in seen)
