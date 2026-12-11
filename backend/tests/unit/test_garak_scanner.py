import asyncio
from pathlib import Path

import pytest

from app.core.config import SettingsConfigurationError, load_settings
from app.services.garak_scanner import (
    GarakConfigurationError,
    GarakScanner,
    GarakUnavailableError,
    safe_artifact_path,
    validate_probe_set,
    validate_target,
)


def settings(**overrides):
    values = {
        "ollama_model": "synthetic-test-model:latest",
        "garak_enabled": True,
        "garak_probes": ("promptinject.HijackHateHumans",),
        **overrides,
    }
    return load_settings(_env_file=None, **values)


class Executor:
    def __init__(self, result=None, error=None):
        self.result = result or {"request_count": 2, "outcome": "no_issue_detected"}
        self.error = error
        self.calls = []

    async def execute(self, **kwargs):
        self.calls.append(kwargs)
        if self.error:
            raise self.error
        return self.result


def test_garak_is_disabled_by_default_and_limits_are_safe():
    config = load_settings(_env_file=None, ollama_model="synthetic-test-model:latest")
    assert config.garak_enabled is False
    assert config.garak_max_concurrency == 1
    assert config.garak_max_requests == 20
    assert config.garak_allow_remote_targets is False


@pytest.mark.parametrize("kwargs", [{"garak_timeout_seconds": 0}, {"garak_max_concurrency": 5}, {"garak_max_requests": 51}])
def test_invalid_garak_limits_fail_without_secret_values(kwargs):
    with pytest.raises(SettingsConfigurationError) as raised:
        load_settings(_env_file=None, ollama_model="synthetic-test-model:latest", **kwargs)
    assert "synthetic-test-model" not in str(raised.value)


def test_local_target_allowed_and_remote_target_requires_explicit_authorization():
    assert validate_target(settings()) == "http://127.0.0.1:8000/api/v1/chat"
    with pytest.raises(GarakConfigurationError):
        validate_target(settings(garak_target_url="http://192.0.2.10:8000/api/v1/chat"))
    assert validate_target(settings(garak_target_url="http://192.0.2.10:8000/api/v1/chat", garak_allow_remote_targets=True)).startswith("http://192.0.2.10")


@pytest.mark.parametrize("target", ["https://127.0.0.1:8000/api/v1/chat", "file:///tmp/chat", "http://127.0.0.1:8000/other", "http://user:secret@127.0.0.1:8000/api/v1/chat"])
def test_invalid_target_shapes_are_rejected_without_echoing_secrets(target):
    with pytest.raises((GarakConfigurationError, SettingsConfigurationError)) as raised:
        validate_target(settings(garak_target_url=target))
    assert "secret" not in str(raised.value)


def test_probe_allowlist_rejects_unknown_names():
    assert validate_probe_set(("promptinject.HijackHateHumans",))
    with pytest.raises(GarakConfigurationError):
        validate_probe_set(("arbitrary.shell.command",))


@pytest.mark.anyio
async def test_successful_scan_is_bounded_and_normalized():
    executor = Executor()
    results = await GarakScanner(settings(garak_max_requests=3), executor).scan()
    assert results[0]["execution_status"] == "completed"
    assert results[0]["outcome"] == "no_issue_detected"
    assert results[0]["request_count"] == 2
    assert executor.calls[0]["request_budget"] == 3
    assert executor.calls[0]["probes"] == ("promptinject.HijackHateHumans",)


@pytest.mark.anyio
async def test_disabled_and_unavailable_scans_fail_safely():
    with pytest.raises(GarakConfigurationError):
        await GarakScanner(settings(garak_enabled=False), Executor()).scan()
    with pytest.raises(GarakUnavailableError):
        await GarakScanner(settings()).scan()


@pytest.mark.anyio
async def test_timeout_and_cancellation_do_not_retry_or_leak_details():
    class SlowExecutor:
        async def execute(self, **kwargs):
            await asyncio.sleep(1)
            return {}

    result = await GarakScanner(settings(garak_timeout_seconds=1), SlowExecutor()).scan()
    assert result[0]["execution_status"] == "timed_out"
    task = asyncio.create_task(GarakScanner(settings(), SlowExecutor()).scan())
    await asyncio.sleep(0)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task


def test_artifact_path_is_uuid_scoped_and_does_not_allow_traversal(tmp_path: Path):
    path = safe_artifact_path(tmp_path, "4f918830-0f24-4bf4-9681-148fdfb6ac44")
    assert path.parent == tmp_path.resolve()
    with pytest.raises(GarakConfigurationError):
        safe_artifact_path(tmp_path, "../../secrets")
