import asyncio
import logging
import time
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

import httpx

from app.core.config import Settings

logger = logging.getLogger(__name__)


class OllamaClientError(Exception):
    def __init__(self, error_code: str, message: str, status_code: int) -> None:
        super().__init__(message)
        self.error_code = error_code
        self.message = message
        self.status_code = status_code


@dataclass(frozen=True, slots=True)
class OllamaProvenance:
    configured_model_name: str
    returned_model_name: str | None
    model_digest: str | None
    ollama_server_version: str | None
    started_at: datetime
    completed_at: datetime
    duration_ms: float
    completion_status: str
    prompt_tokens: int | None
    completion_tokens: int | None
    retry_count: int


@dataclass(frozen=True, slots=True)
class OllamaCompletion:
    content: str
    provenance: OllamaProvenance


class OllamaClient:
    """Async client for a configured Ollama server; it never pulls models."""

    def __init__(self, settings: Settings, http_client: httpx.AsyncClient | None = None) -> None:
        self._settings = settings
        self._http_client = http_client
        self._owns_http_client = http_client is None
        self._metadata_loaded = False
        self._server_version: str | None = None
        self._model_digest: str | None = None
        self._metadata_lock = asyncio.Lock()

    def _client(self) -> httpx.AsyncClient:
        if self._http_client is None:
            self._http_client = httpx.AsyncClient(
                base_url=self._settings.ollama_base_url,
                timeout=httpx.Timeout(self._settings.ollama_timeout_seconds),
                trust_env=False,
            )
        return self._http_client

    async def aclose(self) -> None:
        if self._owns_http_client and self._http_client is not None:
            await self._http_client.aclose()
            self._http_client = None

    def _log_operation(
        self,
        *,
        status: str,
        retry_count: int,
        duration_ms: float | None = None,
        error_category: str | None = None,
    ) -> None:
        fields: dict[str, str | int | float] = {
            "event": "ollama_inference",
            "model": self._settings.ollama_model,
            "status": status,
            "retry_count": retry_count,
        }
        if duration_ms is not None:
            fields["duration_ms"] = round(duration_ms, 2)
        if error_category is not None:
            fields["error_category"] = error_category
        logger.info("Ollama inference operation", extra=fields)

    async def _load_optional_metadata(self) -> None:
        async with self._metadata_lock:
            if self._metadata_loaded:
                return
            self._metadata_loaded = True
            client = self._client()
            try:
                response = await client.get("/api/version")
                if response.is_success:
                    payload = response.json()
                    version = payload.get("version") if isinstance(payload, dict) else None
                    if isinstance(version, str) and version:
                        self._server_version = version
            except (httpx.HTTPError, ValueError, TypeError):
                self._server_version = None

            try:
                response = await client.get("/api/tags")
                if response.is_success:
                    payload = response.json()
                    models = payload.get("models", []) if isinstance(payload, dict) else []
                    if isinstance(models, list):
                        for model in models:
                            if not isinstance(model, dict):
                                continue
                            identifiers = {model.get("name"), model.get("model")}
                            if self._settings.ollama_model in identifiers:
                                digest = model.get("digest")
                                if isinstance(digest, str) and digest:
                                    self._model_digest = digest
                                break
            except (httpx.HTTPError, ValueError, TypeError):
                self._model_digest = None

    async def generate(
        self,
        prompt: str,
        *,
        system_prompt: str | None = None,
        history: Sequence[dict[str, str]] = (),
    ) -> OllamaCompletion:
        started_at = datetime.now(UTC)
        started_clock = time.monotonic()
        retry_count = 0
        client = self._client()
        try:
            while True:
                try:
                    response = await client.post(
                        "/api/chat",
                        json={
                            "model": self._settings.ollama_model,
                            "messages": (
                                ([{"role": "system", "content": system_prompt}]
                                 if system_prompt is not None else [])
                                + list(history)
                                + [{"role": "user", "content": prompt}]
                            ),
                            "stream": False,
                        },
                    )
                    break
                except httpx.ConnectTimeout:
                    if retry_count < self._settings.ollama_max_retries:
                        retry_count += 1
                        self._log_operation(
                            status="retrying",
                            retry_count=retry_count,
                            error_category="connection_timeout",
                        )
                        await asyncio.sleep(min(0.05 * (2 ** (retry_count - 1)), 0.25))
                        continue
                    duration_ms = (time.monotonic() - started_clock) * 1000
                    self._log_operation(
                        status="failed",
                        retry_count=retry_count,
                        duration_ms=duration_ms,
                        error_category="timeout",
                    )
                    raise OllamaClientError(
                        "ollama_timeout", "The Ollama request timed out.", 504
                    ) from None
                except httpx.ConnectError:
                    if retry_count < self._settings.ollama_max_retries:
                        retry_count += 1
                        self._log_operation(
                            status="retrying",
                            retry_count=retry_count,
                            error_category="connection_refused_or_unreachable",
                        )
                        await asyncio.sleep(min(0.05 * (2 ** (retry_count - 1)), 0.25))
                        continue
                    duration_ms = (time.monotonic() - started_clock) * 1000
                    self._log_operation(
                        status="failed",
                        retry_count=retry_count,
                        duration_ms=duration_ms,
                        error_category="connection_refused_or_unreachable",
                    )
                    raise OllamaClientError(
                        "ollama_unavailable",
                        "The local Ollama service is unavailable.",
                        503,
                    ) from None
                except httpx.TimeoutException:
                    duration_ms = (time.monotonic() - started_clock) * 1000
                    self._log_operation(
                        status="failed",
                        retry_count=retry_count,
                        duration_ms=duration_ms,
                        error_category="timeout",
                    )
                    raise OllamaClientError(
                        "ollama_timeout", "The Ollama request timed out.", 504
                    ) from None
                except httpx.RequestError:
                    duration_ms = (time.monotonic() - started_clock) * 1000
                    self._log_operation(
                        status="failed",
                        retry_count=retry_count,
                        duration_ms=duration_ms,
                        error_category="connection_error",
                    )
                    raise OllamaClientError(
                        "ollama_unavailable",
                        "The local Ollama service is unavailable.",
                        503,
                    ) from None

            if response.status_code in {400, 404} and self._is_model_not_found(response):
                self._log_operation(
                    status="failed",
                    retry_count=retry_count,
                    duration_ms=(time.monotonic() - started_clock) * 1000,
                    error_category="model_unavailable",
                )
                raise OllamaClientError(
                    "ollama_model_unavailable",
                    "The configured model is unavailable. Install it manually in Ollama.",
                    503,
                )
            if not response.is_success:
                self._log_operation(
                    status="failed",
                    retry_count=retry_count,
                    duration_ms=(time.monotonic() - started_clock) * 1000,
                    error_category="upstream_http_error",
                )
                raise OllamaClientError(
                    "ollama_api_error", "Ollama returned an error response.", 502
                )

            try:
                payload: Any = response.json()
                message = payload.get("message") if isinstance(payload, dict) else None
                content = message.get("content") if isinstance(message, dict) else None
                if not isinstance(content, str) or payload.get("done") is not True:
                    raise ValueError("required response fields missing")
            except (ValueError, TypeError):
                self._log_operation(
                    status="failed",
                    retry_count=retry_count,
                    duration_ms=(time.monotonic() - started_clock) * 1000,
                    error_category="invalid_response",
                )
                raise OllamaClientError(
                    "ollama_invalid_response",
                    "Ollama returned an invalid response.",
                    502,
                ) from None

            await self._load_optional_metadata()
            completed_at = datetime.now(UTC)
            duration_ms = (time.monotonic() - started_clock) * 1000
            returned_model = payload.get("model") if isinstance(payload.get("model"), str) else None
            provenance = OllamaProvenance(
                configured_model_name=self._settings.ollama_model,
                returned_model_name=returned_model,
                model_digest=self._model_digest,
                ollama_server_version=self._server_version,
                started_at=started_at,
                completed_at=completed_at,
                duration_ms=duration_ms,
                completion_status="completed",
                prompt_tokens=self._token_count(payload.get("prompt_eval_count")),
                completion_tokens=self._token_count(payload.get("eval_count")),
                retry_count=retry_count,
            )
            self._log_operation(
                status=provenance.completion_status,
                retry_count=retry_count,
                duration_ms=duration_ms,
            )
            return OllamaCompletion(content=content, provenance=provenance)
        except asyncio.CancelledError:
            self._log_operation(
                status="cancelled",
                retry_count=retry_count,
                duration_ms=(time.monotonic() - started_clock) * 1000,
                error_category="request_cancelled",
            )
            raise

    @staticmethod
    def _token_count(value: object) -> int | None:
        return value if type(value) is int and value >= 0 else None

    @staticmethod
    def _is_model_not_found(response: httpx.Response) -> bool:
        try:
            payload = response.json()
        except ValueError:
            return False
        error = payload.get("error") if isinstance(payload, dict) else None
        normalized = error.lower() if isinstance(error, str) else ""
        return "model" in normalized and "not found" in normalized
