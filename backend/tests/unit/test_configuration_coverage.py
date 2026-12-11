import pytest

from app.core.config import SettingsConfigurationError, load_settings


def test_configuration_defaults_are_bounded_and_local():
    config = load_settings(_env_file=None, ollama_model="synthetic-test-model:latest")

    assert config.app_env == "development"
    assert config.backend_host == "127.0.0.1"
    assert config.backend_port == 8000
    assert config.ollama_base_url == "http://127.0.0.1:11434"
    assert config.ollama_timeout_seconds == 60
    assert config.ollama_max_retries == 2
    assert config.api_access_token is None
    assert config.chat_max_concurrent_requests == 4
    assert config.chat_max_sessions == 500
    assert config.chat_session_ttl_seconds == 3600
    assert config.chat_rate_limit_per_minute == 30


def test_required_model_setting_fails_without_reading_env_file(monkeypatch):
    monkeypatch.delenv("OLLAMA_MODEL", raising=False)

    with pytest.raises(SettingsConfigurationError) as raised:
        load_settings(_env_file=None)

    assert "ollama_model" in str(raised.value)
    assert "synthetic-test-model" not in str(raised.value)


@pytest.mark.parametrize(
    "overrides",
    [
        {"backend_port": 0},
        {"backend_port": 65536},
        {"ollama_timeout_seconds": 0},
        {"ollama_timeout_seconds": 601},
        {"ollama_max_retries": -1},
        {"ollama_max_retries": 6},
        {"chat_max_concurrent_requests": 0},
        {"chat_max_sessions": 0},
        {"chat_session_ttl_seconds": 59},
        {"chat_rate_limit_per_minute": 601},
    ],
)
def test_invalid_numeric_settings_fail_clearly_without_values(overrides):
    with pytest.raises(SettingsConfigurationError) as raised:
        load_settings(_env_file=None, ollama_model="synthetic-test-model:latest", **overrides)

    assert "synthetic-test-model" not in str(raised.value)
    assert "Invalid application configuration for:" in str(raised.value)


@pytest.mark.parametrize(
    "base_url",
    [
        "file:///tmp/ollama",
        "http://user:password@127.0.0.1:11434",
        "https://ollama.example.invalid/path",
        "http://bad host:11434",
    ],
)
def test_invalid_ollama_origins_are_rejected(base_url):
    with pytest.raises(SettingsConfigurationError) as raised:
        load_settings(
            _env_file=None,
            ollama_model="synthetic-test-model:latest",
            ollama_base_url=base_url,
        )

    assert "password" not in str(raised.value)
    assert "example.invalid" not in str(raised.value)
