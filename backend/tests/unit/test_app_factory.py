import json
import logging
from unittest.mock import AsyncMock
from uuid import UUID

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from pydantic import BaseModel

from app.core.config import Settings, SettingsConfigurationError, load_settings
from app.core.logging import JsonFormatter
from app.core.request_context import request_id_context
from app.main import create_app


def make_settings(**overrides: object) -> Settings:
    values: dict[str, object] = {"app_env": "test", "ollama_model": "llama3.2:latest"}
    values.update(overrides)
    return load_settings(_env_file=None, **values)


async def request(
    app: FastAPI,
    method: str,
    path: str,
    *,
    headers: dict[str, str] | None = None,
    json_body: object | None = None,
) -> tuple[int, dict[str, str], dict[str, object]]:
    async with AsyncClient(
        transport=ASGITransport(app=app, raise_app_exceptions=False),
        base_url="http://test",
    ) as client:
        response = await client.request(method, path, headers=headers, json=json_body)
    return response.status_code, dict(response.headers), response.json()


def test_application_factory_creates_independent_configured_app() -> None:
    settings = make_settings(app_env="test")

    application = create_app(settings)

    assert isinstance(application, FastAPI)
    assert application.title == "AI Red-Team Lab API"
    assert application.state.settings is settings


@pytest.mark.anyio
async def test_health_endpoint_matches_documented_contract() -> None:
    status, _, body = await request(create_app(make_settings()), "GET", "/api/v1/health")

    assert status == 200
    assert body == {"status": "ok", "environment": "test"}


@pytest.mark.anyio
async def test_readiness_does_not_claim_external_dependencies_are_healthy() -> None:
    status, _, body = await request(create_app(make_settings()), "GET", "/api/v1/ready")

    assert status == 200
    assert body == {"status": "ready", "database": "not_checked", "ollama": "not_checked"}


def test_invalid_configuration_fails_with_field_names_without_input_values() -> None:
    with pytest.raises(SettingsConfigurationError) as raised:
        load_settings(_env_file=None, app_env="dummy-secret-sentinel")

    assert "app_env" in str(raised.value)
    assert "dummy-secret-sentinel" not in str(raised.value)


@pytest.mark.anyio
async def test_validation_errors_use_common_error_envelope_without_input_echo() -> None:
    class Payload(BaseModel):
        count: int

    application = create_app(make_settings())

    @application.post("/test-validation")
    def test_validation_route(payload: Payload) -> dict[str, int]:
        return {"count": payload.count}

    status, headers, body = await request(
        application,
        "POST",
        "/test-validation",
        json_body={"count": "password-that-must-not-echo"},
    )

    assert status == 422
    assert body["error_code"] == "validation_error"
    assert body["message"] == "The request did not match the required schema."
    assert body["details"] == [{"field": "body.count", "reason": "Invalid or missing value."}]
    assert body["request_id"] == headers["x-request-id"]
    assert "password-that-must-not-echo" not in json.dumps(body)
    UUID(str(body["request_id"]))


@pytest.mark.anyio
async def test_unexpected_errors_are_sanitized(caplog: pytest.LogCaptureFixture) -> None:
    application = create_app(make_settings())

    @application.get("/test-exception")
    def test_exception_route() -> None:
        raise RuntimeError("dummy-secret /private/path/settings.env")

    status, headers, body = await request(application, "GET", "/test-exception")

    assert status == 500
    assert body["error_code"] == "internal_error"
    assert body["message"] == "An unexpected error occurred."
    assert body["request_id"] == headers["x-request-id"]
    assert "dummy-secret" not in json.dumps(body)
    assert "/private/path" not in json.dumps(body)
    assert "dummy-secret" not in caplog.text
    assert "/private/path" not in caplog.text


@pytest.mark.anyio
async def test_request_id_is_generated_and_valid_id_is_propagated() -> None:
    application = create_app(make_settings())
    generated_status, generated_headers, generated_body = await request(
        application, "GET", "/api/v1/health"
    )
    supplied_id = "4f918830-0f24-4bf4-9681-148fdfb6ac44"
    supplied_status, supplied_headers, supplied_body = await request(
        application,
        "GET",
        "/api/v1/health",
        headers={"X-Request-ID": supplied_id},
    )

    assert generated_status == supplied_status == 200
    UUID(generated_headers["x-request-id"])
    assert generated_body["status"] == supplied_body["status"] == "ok"
    assert supplied_headers["x-request-id"] == supplied_id


@pytest.mark.anyio
async def test_invalid_request_id_is_replaced() -> None:
    status, headers, _ = await request(
        create_app(make_settings()),
        "GET",
        "/api/v1/health",
        headers={"X-Request-ID": "not-a-uuid-secret"},
    )

    assert status == 200
    UUID(headers["x-request-id"])
    assert headers["x-request-id"] != "not-a-uuid-secret"


@pytest.mark.anyio
async def test_cors_allows_configured_origin_and_omits_header_for_other_origins() -> None:
    application = create_app(make_settings(cors_allowed_origins=("http://localhost:4200",)))
    _, allowed_headers, _ = await request(
        application,
        "GET",
        "/api/v1/health",
        headers={"Origin": "http://localhost:4200"},
    )
    _, rejected_headers, _ = await request(
        application,
        "GET",
        "/api/v1/health",
        headers={"Origin": "https://unconfigured.example"},
    )

    assert allowed_headers["access-control-allow-origin"] == "http://localhost:4200"
    assert "access-control-allow-origin" not in rejected_headers


def test_structured_logs_redact_secrets_and_include_request_id() -> None:
    record = logging.makeLogRecord(
        {
            "name": "test.logger",
            "levelno": logging.INFO,
            "levelname": "INFO",
            "msg": "SUPABASE_DATABASE_URL=postgresql://test:dummy-password@db.invalid/postgres "
            "Authorization: Bearer dummy-token",
            "args": (),
        }
    )
    token = request_id_context.set("4f918830-0f24-4bf4-9681-148fdfb6ac44")
    try:
        result = JsonFormatter().format(record)
    finally:
        request_id_context.reset(token)
    decoded = json.loads(result)

    assert decoded["logger"] == "test.logger"
    assert decoded["request_id"] == "4f918830-0f24-4bf4-9681-148fdfb6ac44"
    assert "dummy-password" not in result
    assert "dummy-token" not in result
    assert "[REDACTED]" in result


def test_default_server_configuration_binds_only_to_localhost() -> None:
    settings = load_settings(_env_file=None, ollama_model="llama3.2:latest")
    assert settings.backend_host == "127.0.0.1"
    assert settings.ollama_base_url == "http://127.0.0.1:11434"


def test_ollama_model_must_be_explicitly_configured(monkeypatch) -> None:
    monkeypatch.delenv("OLLAMA_MODEL", raising=False)
    with pytest.raises(SettingsConfigurationError, match="ollama_model"):
        load_settings(_env_file=None)


def test_cors_configuration_rejects_wildcard_non_origin_and_empty_values() -> None:
    for invalid_origin in ("*", "https://example.invalid/path", "file:///tmp"):
        with pytest.raises(SettingsConfigurationError):
            load_settings(_env_file=None, cors_allowed_origins=(invalid_origin,))
    with pytest.raises(SettingsConfigurationError):
        load_settings(_env_file=None, cors_allowed_origins=())


def test_malformed_cors_environment_value_fails_without_echo(monkeypatch) -> None:
    monkeypatch.setenv("CORS_ALLOWED_ORIGINS", "dummy-secret-malformed-json")

    with pytest.raises(SettingsConfigurationError) as raised:
        load_settings(_env_file=None)

    assert "dummy-secret-malformed-json" not in str(raised.value)
    assert "Invalid application configuration format" in str(raised.value)


def test_production_requires_explicit_cors_origins() -> None:
    with pytest.raises(SettingsConfigurationError, match="application settings"):
        load_settings(_env_file=None, app_env="production", ollama_model="llama3.2:latest")

    configured = load_settings(
        _env_file=None,
        app_env="production",
        cors_allowed_origins=("https://dashboard.example.test",),
        ollama_model="llama3.2:latest",
        api_access_token="dummy-local-token",
    )
    assert configured.cors_allowed_origins == ("https://dashboard.example.test",)


def test_application_factory_rejects_invalid_environment_before_startup(monkeypatch) -> None:
    monkeypatch.delenv("OLLAMA_MODEL", raising=False)
    monkeypatch.setattr("app.main.get_settings", lambda: load_settings(_env_file=None))

    with pytest.raises(SettingsConfigurationError, match="ollama_model"):
        create_app()


@pytest.mark.anyio
async def test_application_lifespan_closes_its_ollama_client(monkeypatch) -> None:
    monkeypatch.setattr("app.main.configure_logging", lambda: None)
    application = create_app(make_settings())
    client = application.state.ollama_client
    close = AsyncMock()
    monkeypatch.setattr(client, "aclose", close)

    async with application.router.lifespan_context(application):
        assert application.state.ollama_client is client

    close.assert_awaited_once()
