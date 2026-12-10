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
    supabase_url: str | None = None
    supabase_anon_key: SecretStr | None = None
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "llama3.2:latest"
    ollama_request_timeout: int = Field(default=60, ge=1, le=600)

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
