from functools import lru_cache
from pathlib import Path
from typing import Any, Literal, cast
from urllib.parse import urlsplit

from pydantic import Field, SecretStr, ValidationError, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic_settings.exceptions import SettingsError

ENV_FILE = Path(__file__).resolve().parents[3] / ".env"


class SettingsConfigurationError(ValueError):
    """Configuration error with field names only, never rejected input values."""


class Settings(BaseSettings):
    app_env: Literal["development", "test", "production"] = "development"
    backend_host: str = "127.0.0.1"
    backend_port: int = Field(default=8000, ge=1, le=65535)
    cors_allowed_origins: tuple[str, ...] = (
        "http://localhost:4200",
        "http://127.0.0.1:4200",
    )
    supabase_database_url: SecretStr | None = None
    database_url: SecretStr | None = None
    database_pool_size: int = Field(default=5, ge=1, le=20)
    database_max_overflow: int = Field(default=5, ge=0, le=20)
    database_pool_timeout: int = Field(default=30, ge=1, le=120)
    supabase_url: str | None = None
    supabase_anon_key: SecretStr | None = None
    api_access_token: SecretStr | None = None
    ollama_base_url: str = "http://127.0.0.1:11434"
    ollama_model: str = Field(min_length=1, max_length=160)
    ollama_timeout_seconds: int = Field(default=60, ge=1, le=600)
    ollama_max_retries: int = Field(default=2, ge=0, le=5)
    garak_enabled: bool = False
    garak_target_url: str = "http://127.0.0.1:8000/api/v1/chat"
    garak_target_type: Literal["ollama-chat", "http-chat"] = "http-chat"
    garak_probes: tuple[str, ...] = ()
    garak_timeout_seconds: int = Field(default=60, ge=1, le=600)
    garak_max_concurrency: int = Field(default=1, ge=1, le=4)
    garak_max_requests: int = Field(default=20, ge=1, le=50)
    garak_allow_remote_targets: bool = False
    garak_artifact_directory: Path = Path(".artifacts/garak")
    pyrit_enabled: bool = False
    pyrit_max_iterations: int = Field(default=1, ge=1, le=5)
    pyrit_max_turns: int = Field(default=4, ge=1, le=8)
    pyrit_max_requests: int = Field(default=8, ge=1, le=20)
    pyrit_timeout_seconds: int = Field(default=60, ge=1, le=600)
    pyrit_max_concurrency: int = Field(default=1, ge=1, le=2)
    pyrit_artifact_directory: Path = Path(".artifacts/pyrit")
    chatbot_system_prompt: str | None = Field(default=None, max_length=8000)
    chat_max_concurrent_requests: int = Field(default=4, ge=1, le=32)
    chat_max_sessions: int = Field(default=500, ge=1, le=10000)
    chat_session_ttl_seconds: int = Field(default=3600, ge=60, le=86400)
    chat_rate_limit_per_minute: int = Field(default=30, ge=1, le=600)

    @field_validator("ollama_base_url")
    @classmethod
    def validate_ollama_base_url(cls, value: str) -> str:
        parsed = urlsplit(value)
        try:
            _ = parsed.port
        except ValueError as exc:
            raise ValueError("OLLAMA_BASE_URL must contain a valid port") from exc
        if (
            parsed.scheme not in {"http", "https"}
            or not parsed.netloc
            or not parsed.hostname
            or any(character.isspace() for character in value)
            or parsed.path not in {"", "/"}
            or parsed.query
            or parsed.fragment
            or parsed.username
            or parsed.password
        ):
            raise ValueError(
                "OLLAMA_BASE_URL must be an HTTP(S) origin without credentials or path"
            )
        return value.rstrip("/")

    @field_validator("ollama_model")
    @classmethod
    def validate_ollama_model(cls, value: str) -> str:
        model = value.strip()
        if not model:
            raise ValueError("OLLAMA_MODEL must be explicitly configured")
        return model

    @field_validator("garak_target_url")
    @classmethod
    def validate_garak_target_url(cls, value: str) -> str:
        parsed = urlsplit(value)
        if (
            parsed.scheme != "http"
            or parsed.hostname is None
            or parsed.username
            or parsed.password
            or parsed.query
            or parsed.fragment
            or parsed.path != "/api/v1/chat"
        ):
            raise ValueError("GARAK_TARGET_URL must be an HTTP chat endpoint without credentials")
        try:
            if parsed.port is None or not 1 <= parsed.port <= 65535:
                raise ValueError
        except ValueError as exc:
            raise ValueError("GARAK_TARGET_URL must contain a valid port") from exc
        return value

    @field_validator("garak_probes", mode="before")
    @classmethod
    def normalize_garak_probes(cls, value: object) -> object:
        if isinstance(value, str):
            return tuple(item.strip() for item in value.split(",") if item.strip())
        return value

    @field_validator("garak_artifact_directory")
    @classmethod
    def validate_garak_artifact_directory(cls, value: Path) -> Path:
        if value.is_absolute() and ".." in value.parts:
            raise ValueError("GARAK_ARTIFACT_DIRECTORY must not contain parent traversal")
        return value

    @field_validator("cors_allowed_origins")
    @classmethod
    def validate_cors_allowed_origins(cls, origins: tuple[str, ...]) -> tuple[str, ...]:
        if not origins:
            raise ValueError("at least one explicit CORS origin is required")
        for origin in origins:
            parsed = urlsplit(origin)
            if (
                parsed.scheme not in {"http", "https"}
                or not parsed.netloc
                or parsed.path not in {"", "/"}
                or parsed.query
                or parsed.fragment
                or parsed.username
                or parsed.password
                or "*" in origin
            ):
                raise ValueError("CORS values must be explicit HTTP(S) origins")
        return origins

    @model_validator(mode="after")
    def require_explicit_production_origins(self) -> "Settings":
        if self.app_env == "production" and "cors_allowed_origins" not in self.model_fields_set:
            raise ValueError("CORS_ALLOWED_ORIGINS must be configured in production")
        if self.app_env == "production" and (
            self.api_access_token is None or not self.api_access_token.get_secret_value().strip()
        ):
            raise ValueError("API_ACCESS_TOKEN must be configured in production")
        return self

    model_config = SettingsConfigDict(
        env_file=ENV_FILE,
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )


def load_settings(*, _env_file: str | Path | None = ENV_FILE, **overrides: object) -> Settings:
    try:
        settings_type = cast(Any, Settings)
        return settings_type(_env_file=_env_file, **overrides)
    except ValidationError as exc:
        fields = sorted({".".join(str(part) for part in error["loc"]) for error in exc.errors()})
        field_list = ", ".join(fields) or "application settings"
        raise SettingsConfigurationError(
            f"Invalid application configuration for: {field_list}"
        ) from None
    except SettingsError:
        raise SettingsConfigurationError(
            "Invalid application configuration format; review environment variable values"
        ) from None


@lru_cache
def get_settings() -> Settings:
    return load_settings()
