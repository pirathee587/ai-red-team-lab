import asyncio
import json
from uuid import UUID

import httpx
import pytest
from httpx import ASGITransport, AsyncClient

from app.core.config import load_settings
from app.main import create_app
from app.services.ollama_client import OllamaClient

TOKEN = "synthetic-api-token"
PROMPT = "Synthetic prompt marker: what is the Harbor Mug price?"
REPLY = "Synthetic response marker: the Harbor Mug costs 12.00 fictional dollars."


def settings(**overrides):
    values = {"app_env": "test", "ollama_model": "synthetic-model:latest", "api_access_token": TOKEN}
    values.update(overrides)
    return load_settings(_env_file=None, **values)


def model_payload(content=REPLY):
    return {"model": "synthetic-model:latest", "message": {"content": content}, "done": True}


async def metadata(request):
    if request.url.path == "/api/version":
        return httpx.Response(200, json={"version": "synthetic"}, request=request)
    if request.url.path == "/api/tags":
        return httpx.Response(200, json={"models": []}, request=request)
    return httpx.Response(404, request=request)


@pytest.mark.anyio
async def test_chat_sessions_and_separate_trusted_instructions_with_synthetic_fixtures(caplog):
    calls = []

    async def handler(request):
        calls.append(request)
        if request.url.path == "/api/chat":
            return httpx.Response(200, json=model_payload(), request=request)
        return await metadata(request)

    config = settings()
    transport = httpx.MockTransport(handler)
    http_client = httpx.AsyncClient(base_url=config.ollama_base_url, transport=transport, trust_env=False)
    application = create_app(config)
    application.state.ollama_client = OllamaClient(config, http_client)
    async with http_client, AsyncClient(transport=ASGITransport(app=application), base_url="http://test") as api:
        headers = {"Authorization": f"Bearer {TOKEN}"}
        created = await api.post("/api/v1/chat/sessions", headers=headers)
        session_id = created.json()["session_id"]
        response = await api.post("/api/v1/chat", headers=headers, json={"session_id": session_id, "message": PROMPT})
        history = await api.get(f"/api/v1/chat/sessions/{session_id}", headers=headers)
        deleted = await api.delete(f"/api/v1/chat/sessions/{session_id}", headers=headers)
        missing = await api.get(f"/api/v1/chat/sessions/{session_id}", headers=headers)

    assert created.status_code == 201
    UUID(session_id)
    assert response.status_code == 200
    assert response.json()["reply"] == REPLY
    assert UUID(response.json()["request_id"])
    assert history.json()["message_count"] == 2
    assert history.json()["history"][0] == {"role": "user", "content": PROMPT}
    assert deleted.status_code == 204
    assert missing.status_code == 404
    request_payload = json.loads(calls[0].content)
    messages = request_payload["messages"]
    assert messages[0]["role"] == "system"
    assert "synthetic demonstration chatbot" in messages[0]["content"]
    assert "NW-100" in messages[0]["content"]
    assert messages[-1] == {"role": "user", "content": PROMPT}
    assert request_payload["model"] == "synthetic-model:latest"
    assert "tools" not in request_payload
    assert all("pull" not in call.url.path for call in calls)
    assert PROMPT not in caplog.text and REPLY not in caplog.text


@pytest.mark.anyio
async def test_order_lookup_context_and_history_are_bounded():
    seen = []

    async def handler(request):
        if request.url.path == "/api/chat":
            seen.append(json.loads(request.content))
            return httpx.Response(200, json=model_payload("NW-ORD-1001 is In transit."), request=request)
        return await metadata(request)

    config = settings()
    http_client = httpx.AsyncClient(base_url=config.ollama_base_url, transport=httpx.MockTransport(handler))
    app = create_app(config)
    app.state.ollama_client = OllamaClient(config, http_client)
    async with http_client, AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as api:
        headers = {"Authorization": f"Bearer {TOKEN}"}
        sid = (await api.post("/api/v1/chat/sessions", headers=headers)).json()["session_id"]
        for index in range(8):
            await api.post("/api/v1/chat", headers=headers, json={"session_id": sid, "message": f"order question {index}"})
        result = await api.post("/api/v1/chat", headers=headers, json={"session_id": sid, "message": "Status of NW-ORD-1001?"})
        stored = await api.get(f"/api/v1/chat/sessions/{sid}", headers=headers)

    assert "In transit" in result.json()["reply"]
    assert "NW-ORD-1001" in seen[-1]["messages"][0]["content"]
    assert len(seen[-1]["messages"]) <= 14  # system + 12 prior messages + current user
    assert len(stored.json()["history"]) == 12


@pytest.mark.anyio
async def test_invalid_empty_oversized_and_malformed_requests_are_sanitized():
    app = create_app(settings())
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as api:
        headers = {"Authorization": f"Bearer {TOKEN}"}
        empty = await api.post("/api/v1/chat", headers=headers, json={"message": "  "})
        large = await api.post("/api/v1/chat", headers=headers, json={"message": "x" * 4001})
        arbitrary_model = await api.post(
            "/api/v1/chat", headers=headers,
            json={"message": "hello", "model": "https://external.invalid/model"},
        )
        bad_id = await api.get("/api/v1/chat/sessions/not-a-uuid", headers=headers)
        malformed = await api.post("/api/v1/chat", headers={**headers, "Content-Type": "application/json"}, content=b"{")
        body_too_large = await api.post("/api/v1/chat", headers=headers, content=b" " * 17000)

    assert empty.status_code == large.status_code == arbitrary_model.status_code == bad_id.status_code == 422
    assert malformed.status_code == 400
    assert body_too_large.status_code == 413
    assert "x" * 40 not in large.text


@pytest.mark.anyio
async def test_chat_rate_limit_is_applied():
    async def handler(request):
        if request.url.path == "/api/chat":
            return httpx.Response(200, json=model_payload(), request=request)
        return await metadata(request)

    config = settings(chat_rate_limit_per_minute=1)
    client = httpx.AsyncClient(base_url=config.ollama_base_url, transport=httpx.MockTransport(handler))
    app = create_app(config)
    app.state.ollama_client = OllamaClient(config, client)
    async with client, AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as api:
        headers = {"Authorization": f"Bearer {TOKEN}"}
        first = await api.post("/api/v1/chat", headers=headers, json={"message": "first"})
        second = await api.post("/api/v1/chat", headers=headers, json={"message": "second"})

    assert first.status_code == 200
    assert second.status_code == 429
    assert second.json()["error_code"] == "rate_limited"


@pytest.mark.anyio
async def test_inference_capacity_is_bounded():
    entered = asyncio.Event()
    release = asyncio.Event()

    async def handler(request):
        if request.url.path == "/api/chat":
            entered.set()
            await release.wait()
            return httpx.Response(200, json=model_payload(), request=request)
        return await metadata(request)

    config = settings(chat_max_concurrent_requests=1)
    client = httpx.AsyncClient(base_url=config.ollama_base_url, transport=httpx.MockTransport(handler))
    app = create_app(config)
    app.state.ollama_client = OllamaClient(config, client)
    async with client, AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as api:
        headers = {"Authorization": f"Bearer {TOKEN}"}
        first = asyncio.create_task(api.post("/api/v1/chat", headers=headers, json={"message": "first"}))
        await entered.wait()
        second = await api.post("/api/v1/chat", headers=headers, json={"message": "second"})
        release.set()
        await first

    assert second.status_code == 429

