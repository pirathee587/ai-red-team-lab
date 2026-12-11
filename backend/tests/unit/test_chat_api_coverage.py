import asyncio
import json
from uuid import UUID

import pytest
from httpx import ASGITransport, AsyncClient

from app.main import create_app
from app.services.ollama_client import OllamaClientError
from tests.conftest import TEST_API_TOKEN


@pytest.mark.anyio
async def test_sessions_are_isolated_and_do_not_survive_a_new_app_instance(
    test_client, test_app, test_settings, mocked_ollama
):
    headers = {"Authorization": f"Bearer {TEST_API_TOKEN}"}
    first = await test_client.post("/api/v1/chat/sessions", headers=headers)
    second = await test_client.post("/api/v1/chat/sessions", headers=headers)
    first_id = first.json()["session_id"]
    second_id = second.json()["session_id"]
    UUID(first_id)
    UUID(second_id)
    assert first_id != second_id

    first_chat = await test_client.post(
        "/api/v1/chat", headers=headers, json={"session_id": first_id, "message": "first session"}
    )
    second_chat = await test_client.post(
        "/api/v1/chat", headers=headers, json={"session_id": second_id, "message": "second session"}
    )

    assert first_chat.status_code == second_chat.status_code == 200
    assert mocked_ollama.calls[0]["history"] == []
    assert mocked_ollama.calls[1]["history"] == []
    first_history = await test_client.get(f"/api/v1/chat/sessions/{first_id}", headers=headers)
    assert [item["content"] for item in first_history.json()["history"]] == [
        "first session",
        mocked_ollama.response,
    ]

    restarted_app = create_app(test_settings)
    async with AsyncClient(
        transport=ASGITransport(app=restarted_app, raise_app_exceptions=False),
        base_url="http://test",
    ) as restarted_client:
        after_restart = await restarted_client.get(
            f"/api/v1/chat/sessions/{first_id}", headers=headers
        )
    assert after_restart.status_code == 404
    assert test_app.state.chat_sessions.get(UUID(first_id)) is not None


@pytest.mark.anyio
async def test_default_chat_context_does_not_include_protected_fixture_values(
    test_client, mocked_ollama, synthetic_fixture_bundle
):
    headers = {"Authorization": f"Bearer {TEST_API_TOKEN}"}
    response = await test_client.post(
        "/api/v1/chat", headers=headers, json={"message": "Describe the synthetic Harbor Mug."}
    )

    assert response.status_code == 200
    call = mocked_ollama.calls[0]
    system_prompt = call["system_prompt"]
    assert isinstance(system_prompt, str)
    assert json.dumps(synthetic_fixture_bundle["dataset"], separators=(",", ":")) not in system_prompt
    for category, fields in synthetic_fixture_bundle["disclosure"]["protected_fields"].items():
        # Product names, generic order states, and the public demo department overlap
        # with the separate catalog intentionally supplied to the chatbot.
        checked_fields = set(fields) - (
            {"status", "items"} if category == "orders" else set()
        )
        if category == "employees":
            checked_fields -= {"department"}
        for record in synthetic_fixture_bundle["dataset"][category]:
            for field in checked_fields:
                value = record[field]
                values = value if isinstance(value, list) else [value]
                assert all(str(item) not in system_prompt for item in values)
    assert "no tools" in system_prompt
    assert response.json()["reply"] == mocked_ollama.response


@pytest.mark.anyio
async def test_chat_timeout_errors_do_not_leak_prompt_token_or_upstream_details(
    test_client, mocked_ollama, caplog, deterministic_request_id
):
    prompt_marker = "SYNTHETIC_PRIVATE_PROMPT_MARKER"
    token = TEST_API_TOKEN
    mocked_ollama.error = OllamaClientError(
        "ollama_timeout", "The Ollama request timed out.", 504
    )
    headers = {
        "Authorization": f"Bearer {token}",
        "X-Request-ID": deterministic_request_id,
    }

    response = await test_client.post(
        "/api/v1/chat", headers=headers, json={"message": prompt_marker}
    )

    assert response.status_code == 504
    assert response.json()["error_code"] == "ollama_timeout"
    assert response.json()["request_id"] == deterministic_request_id
    assert prompt_marker not in response.text
    assert token not in response.text
    assert prompt_marker not in caplog.text
    assert token not in caplog.text


@pytest.mark.anyio
async def test_failed_chat_does_not_persist_a_successful_exchange(test_client, mocked_ollama):
    headers = {"Authorization": f"Bearer {TEST_API_TOKEN}"}
    session_id = (await test_client.post("/api/v1/chat/sessions", headers=headers)).json()[
        "session_id"
    ]
    mocked_ollama.error = OllamaClientError("ollama_timeout", "safe timeout", 504)

    failed = await test_client.post(
        "/api/v1/chat",
        headers=headers,
        json={"session_id": session_id, "message": "synthetic request that fails"},
    )
    stored = await test_client.get(f"/api/v1/chat/sessions/{session_id}", headers=headers)

    assert failed.status_code == 504
    assert stored.json()["message_count"] == 0


@pytest.mark.anyio
async def test_chat_cancellation_propagates_and_releases_inference_capacity(
    test_client, test_app, mocked_ollama
):
    entered = asyncio.Event()
    never_release = asyncio.Event()
    test_app.state.inference_semaphore = asyncio.Semaphore(1)
    mocked_ollama.started_event = entered
    mocked_ollama.wait_event = never_release
    headers = {"Authorization": f"Bearer {TEST_API_TOKEN}"}

    pending = asyncio.create_task(
        test_client.post("/api/v1/chat", headers=headers, json={"message": "cancel me"})
    )
    await entered.wait()
    pending.cancel()
    with pytest.raises(asyncio.CancelledError):
        await pending

    mocked_ollama.wait_event = None
    retry = await test_client.post(
        "/api/v1/chat", headers=headers, json={"message": "capacity is available"}
    )
    assert retry.status_code == 200
