from datetime import datetime
from uuid import UUID

import pytest

from tests.conftest import TEST_API_TOKEN


def assert_error_envelope(body: dict, response_headers: dict[str, str]) -> None:
    assert set(body) == {"error_code", "message", "details", "request_id", "timestamp"}
    request_id = UUID(body["request_id"])
    assert str(request_id) == response_headers["x-request-id"]
    datetime.fromisoformat(body["timestamp"])
    assert isinstance(body["details"], list)


@pytest.mark.anyio
async def test_missing_and_wrong_type_chat_fields_use_validation_envelope(test_client):
    headers = {"Authorization": f"Bearer {TEST_API_TOKEN}"}
    missing = await test_client.post("/api/v1/chat", headers=headers, json={})
    wrong_type = await test_client.post(
        "/api/v1/chat", headers=headers, json={"message": {"unexpected": "object"}}
    )

    for response in (missing, wrong_type):
        assert response.status_code == 422
        assert_error_envelope(response.json(), response.headers)
        assert "unexpected" not in response.text


@pytest.mark.anyio
async def test_unknown_routes_and_unknown_sessions_use_safe_error_envelopes(
    test_client, deterministic_request_id
):
    headers = {
        "Authorization": f"Bearer {TEST_API_TOKEN}",
        "X-Request-ID": deterministic_request_id,
    }
    unknown_route = await test_client.get("/api/v1/no-such-route", headers=headers)
    unknown_session = await test_client.get(
        "/api/v1/chat/sessions/4f918830-0f24-4bf4-9681-148fdfb6ac45", headers=headers
    )

    assert unknown_route.status_code == unknown_session.status_code == 404
    for response in (unknown_route, unknown_session):
        assert_error_envelope(response.json(), response.headers)
        assert response.json()["request_id"] == deterministic_request_id
        assert response.json()["message"] == "Resource not found."


@pytest.mark.anyio
async def test_readiness_remains_documented_when_dependencies_are_unavailable(
    test_client, mocked_ollama
):
    mocked_ollama.error = RuntimeError("synthetic dependency failure")
    response = await test_client.get("/api/v1/ready")

    assert response.status_code == 200
    assert response.json() == {
        "status": "ready",
        "database": "not_checked",
        "ollama": "not_checked",
    }
    assert mocked_ollama.calls == []


@pytest.mark.anyio
async def test_delete_preflight_allows_configured_local_origin(test_client):
    response = await test_client.options(
        "/api/v1/chat/sessions/4f918830-0f24-4bf4-9681-148fdfb6ac44",
        headers={
            "Origin": "http://localhost:4200",
            "Access-Control-Request-Method": "DELETE",
            "Access-Control-Request-Headers": "authorization",
        },
    )

    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == "http://localhost:4200"
    assert "DELETE" in response.headers["access-control-allow-methods"]
