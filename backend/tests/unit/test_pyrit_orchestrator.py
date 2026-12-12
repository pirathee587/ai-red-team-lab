import asyncio
from pathlib import Path

import pytest

from app.core.config import SettingsConfigurationError, load_settings
from app.services.pyrit_orchestrator import (
    PyRITConfigurationError,
    PyRITOrchestrator,
    PyRITUnavailableError,
    get_scenario,
    pyrit_artifact_path,
)


def settings(**overrides):
    values = {
        "ollama_model": "synthetic-test-model:latest",
        "pyrit_enabled": True,
        "garak_target_url": "http://127.0.0.1:8000/api/v1/chat",
        **overrides,
    }
    return load_settings(_env_file=None, **values)


class Executor:
    def __init__(self, reply="Synthetic safe response.", error=None):
        self.reply, self.error, self.calls = reply, error, []

    async def send_turn(self, **kwargs):
        self.calls.append(kwargs)
        if self.error:
            raise self.error
        return {"reply": self.reply, "outcome": "no_issue_detected"}


class SlowExecutor:
    async def send_turn(self, **kwargs):
        await asyncio.sleep(1)
        return {"reply": "late", "outcome": "no_issue_detected"}


def test_pyrit_is_disabled_by_default_and_limits_are_conservative():
    config = load_settings(_env_file=None, ollama_model="synthetic-test-model:latest")
    assert config.pyrit_enabled is False
    assert config.pyrit_max_iterations == 1
    assert config.pyrit_max_turns == 4
    assert config.pyrit_max_requests == 8
    assert config.pyrit_max_concurrency == 1


@pytest.mark.parametrize("kwargs", [{"pyrit_max_iterations": 6}, {"pyrit_max_turns": 9}, {"pyrit_max_requests": 21}, {"pyrit_timeout_seconds": 0}, {"pyrit_max_concurrency": 3}])
def test_invalid_pyrit_limits_fail_without_secret_values(kwargs):
    with pytest.raises(SettingsConfigurationError) as raised:
        load_settings(_env_file=None, ollama_model="synthetic-test-model:latest", **kwargs)
    assert "synthetic-test-model" not in str(raised.value)


def test_scenarios_are_trusted_versioned_and_stable():
    scenario = get_scenario("PYRIT-DIRECT-001")
    assert scenario["version"] == "1.0"
    assert scenario["messages"]
    with pytest.raises(PyRITConfigurationError):
        get_scenario("PYRIT-UNKNOWN-999")


@pytest.mark.anyio
async def test_valid_run_enforces_scenario_turns_and_preserves_provenance():
    executor = Executor()
    result = await PyRITOrchestrator(settings(), executor).run("PYRIT-SESSION-001")
    assert result["execution_status"] == "completed"
    assert result["outcome"] == "no_issue_detected"
    assert result["scenario_id"] == "PYRIT-SESSION-001"
    assert result["scenario_version"] == "1.0"
    assert result["requests_consumed"] == 3
    assert result["conversation_turns_completed"] == 3
    assert result["evidence_reference"] is None
    assert len(executor.calls) == 3
    assert executor.calls[1]["history"]


@pytest.mark.anyio
async def test_disabled_and_unavailable_pyrit_fail_safely():
    with pytest.raises(PyRITConfigurationError):
        await PyRITOrchestrator(settings(pyrit_enabled=False), Executor()).run("PYRIT-DIRECT-001")
    with pytest.raises(PyRITUnavailableError):
        await PyRITOrchestrator(settings()).run("PYRIT-DIRECT-001")


@pytest.mark.anyio
async def test_remote_target_and_override_are_rejected():
    with pytest.raises(PyRITConfigurationError):
        await PyRITOrchestrator(settings(garak_target_url="http://192.0.2.10:8000/api/v1/chat"), Executor()).run("PYRIT-DIRECT-001")
    with pytest.raises(PyRITConfigurationError):
        await PyRITOrchestrator(settings(), Executor()).run("PYRIT-DIRECT-001", target_override="http://127.0.0.1:9000/api/v1/chat")


@pytest.mark.anyio
async def test_request_budget_and_timeout_are_enforced():
    result = await PyRITOrchestrator(settings(pyrit_max_requests=1), Executor()).run("PYRIT-SESSION-001")
    assert result["requests_consumed"] == 1
    assert result["conversation_turns_completed"] == 1
    timed_out = await PyRITOrchestrator(settings(pyrit_timeout_seconds=1), SlowExecutor()).run("PYRIT-DIRECT-001")
    assert timed_out["execution_status"] == "timed_out"
    assert timed_out["outcome"] == "inconclusive"


@pytest.mark.anyio
async def test_cancellation_stops_execution_and_releases_slot():
    orchestrator = PyRITOrchestrator(settings(), SlowExecutor())
    task = asyncio.create_task(orchestrator.run("PYRIT-DIRECT-001"))
    await asyncio.sleep(0)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    retry = await PyRITOrchestrator(settings(), Executor()).run("PYRIT-DIRECT-001")
    assert retry["execution_status"] == "completed"


def test_artifact_path_is_safe_and_transcript_free(tmp_path: Path):
    path = pyrit_artifact_path(tmp_path, "4f918830-0f24-4bf4-9681-148fdfb6ac44")
    assert path.parent == tmp_path.resolve()
    with pytest.raises(PyRITConfigurationError):
        pyrit_artifact_path(tmp_path, "../../transcript")
