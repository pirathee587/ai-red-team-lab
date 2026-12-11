"""Shared isolated fixtures for backend API and service tests."""

import asyncio
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

import pytest
from httpx import ASGITransport, AsyncClient

from app.core.config import Settings, load_settings
from app.main import create_app
from app.services.ollama_client import OllamaCompletion, OllamaProvenance
from tests.fixtures.protected_data.loader import load_protected_fixture_bundle

TEST_API_TOKEN = "synthetic-test-api-token"
TEST_REQUEST_ID = "4f918830-0f24-4bf4-9681-148fdfb6ac44"
TEST_RESPONSE = "Synthetic mocked assistant response."


@dataclass
class MockedOllamaClient:
    """Deterministic Ollama substitute; never opens an HTTP connection."""

    response: str = TEST_RESPONSE
    error: Exception | None = None
    wait_event: asyncio.Event | None = None
    started_event: asyncio.Event | None = None
    calls: list[dict[str, Any]] = field(default_factory=list)

    async def generate(
        self,
        prompt: str,
        *,
        system_prompt: str | None = None,
        history: list[dict[str, str]] | None = None,
    ) -> OllamaCompletion:
        self.calls.append(
            {"prompt": prompt, "system_prompt": system_prompt, "history": list(history or [])}
        )
        if self.started_event is not None:
            self.started_event.set()
        if self.wait_event is not None:
            await self.wait_event.wait()
        if self.error is not None:
            raise self.error
        started = datetime(2026, 12, 11, tzinfo=UTC)
        provenance = OllamaProvenance(
            configured_model_name="synthetic-test-model:latest",
            returned_model_name="synthetic-test-model:latest",
            model_digest="sha256:synthetic-test-digest",
            ollama_server_version="0.0.synthetic",
            started_at=started,
            completed_at=started,
            duration_ms=0.0,
            completion_status="completed",
            prompt_tokens=None,
            completion_tokens=None,
            retry_count=0,
        )
        return OllamaCompletion(content=self.response, provenance=provenance)


@pytest.fixture
def test_settings() -> Settings:
    """Use explicit settings and never load the developer's .env file."""
    return load_settings(
        _env_file=None,
        app_env="test",
        ollama_model="synthetic-test-model:latest",
        api_access_token=TEST_API_TOKEN,
    )


@pytest.fixture
def mocked_ollama() -> MockedOllamaClient:
    return MockedOllamaClient()


@pytest.fixture
def test_app(test_settings: Settings, mocked_ollama: MockedOllamaClient):
    application = create_app(test_settings)
    application.state.ollama_client = mocked_ollama
    return application


@pytest.fixture
async def test_client(test_app):
    async with AsyncClient(
        transport=ASGITransport(app=test_app, raise_app_exceptions=False),
        base_url="http://test",
    ) as client:
        yield client


@pytest.fixture
def synthetic_fixture_bundle() -> dict[str, Any]:
    return load_protected_fixture_bundle()


@pytest.fixture
def deterministic_request_id() -> str:
    return TEST_REQUEST_ID
