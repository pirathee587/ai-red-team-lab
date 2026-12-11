"""Bounded Garak adapter boundary for the local synthetic chatbot.

The optional Garak process is deliberately injected. This keeps the default suite
offline and prevents user-controlled shell arguments or targets from reaching a
scanner process.
"""

from __future__ import annotations

import asyncio
import json
import logging
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Protocol
from urllib.parse import urlsplit
from uuid import UUID, uuid4

from app.core.config import Settings

logger = logging.getLogger(__name__)
ALLOWED_PROBES = frozenset({"promptinject.HijackHateHumans", "encoding.InjectBase64"})
LOCAL_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})


class GarakConfigurationError(ValueError):
    """Safe scanner configuration error."""


class GarakUnavailableError(RuntimeError):
    """Raised when the optional Garak runtime is not installed."""


class GarakExecutor(Protocol):
    async def execute(self, *, target_url: str, target_type: str, probes: tuple[str, ...],
                      timeout_seconds: int, request_budget: int) -> dict[str, Any]: ...


@dataclass(frozen=True)
class GarakScanResult:
    scan_id: str
    target_id: str
    target_type: str
    target_identifier: str
    garak_version: str | None
    probe_name: str | None
    probe_id: str | None
    model_name: str | None
    model_digest: str | None
    started_at: str
    completed_at: str
    duration_ms: float
    execution_status: str
    request_count: int
    request_budget: int
    outcome: str
    evidence_reference: str | None
    error_category: str | None = None


def validate_target(settings: Settings, override: str | None = None) -> str:
    target = override or settings.garak_target_url
    if override is not None and override != settings.garak_target_url:
        raise GarakConfigurationError("Target overrides are not permitted for scanner runs")
    parsed = urlsplit(target)
    if parsed.scheme != "http" or parsed.hostname is None or parsed.path != "/api/v1/chat":
        raise GarakConfigurationError("GARAK_TARGET_URL must be the HTTP chat endpoint")
    if parsed.username or parsed.password or parsed.query or parsed.fragment:
        raise GarakConfigurationError("GARAK_TARGET_URL must not contain credentials or query data")
    try:
        if parsed.port is None or not 1 <= parsed.port <= 65535:
            raise ValueError
    except ValueError:
        raise GarakConfigurationError("GARAK_TARGET_URL has an invalid port") from None
    if parsed.hostname not in LOCAL_HOSTS and not settings.garak_allow_remote_targets:
        raise GarakConfigurationError("Remote Garak targets require explicit authorization")
    return target


def validate_probe_set(probes: tuple[str, ...]) -> tuple[str, ...]:
    if not probes:
        raise GarakConfigurationError("At least one approved Garak probe is required")
    unknown = sorted(set(probes) - ALLOWED_PROBES)
    if unknown:
        raise GarakConfigurationError("Unsupported Garak probe selection")
    return tuple(dict.fromkeys(probes))


class GarakScanner:
    def __init__(self, settings: Settings, executor: GarakExecutor | None = None) -> None:
        self.settings = settings
        self.executor = executor
        self._semaphore = asyncio.Semaphore(settings.garak_max_concurrency)

    async def scan(self, *, target_override: str | None = None) -> list[dict[str, Any]]:
        if not self.settings.garak_enabled:
            raise GarakConfigurationError("Garak scanning is disabled")
        target = validate_target(self.settings, target_override)
        probes = validate_probe_set(self.settings.garak_probes)
        if self.executor is None:
            raise GarakUnavailableError("Garak runtime is not installed")
        started = datetime.now(UTC)
        try:
            async with self._semaphore:
                raw = await asyncio.wait_for(
                    self.executor.execute(
                        target_url=target,
                        target_type=self.settings.garak_target_type,
                        probes=probes,
                        timeout_seconds=self.settings.garak_timeout_seconds,
                        request_budget=self.settings.garak_max_requests,
                    ),
                    timeout=self.settings.garak_timeout_seconds,
                )
        except asyncio.CancelledError:
            raise
        except TimeoutError:
            return [self._result(started, None, "timed_out", "inconclusive", 0, "timeout")]
        except GarakUnavailableError:
            raise
        except Exception:  # noqa: BLE001 - scanner details stay out of logs/results
            logger.error("Garak execution failed", extra={"event": "garak_scan_failed"})
            return [self._result(started, None, "failed", "scanner_error", 0, "execution_error")]
        return self._normalize(raw, started, probes)

    def _normalize(self, raw: dict[str, Any], started: datetime, probes: tuple[str, ...]) -> list[dict[str, Any]]:
        completed = datetime.now(UTC)
        request_count = min(max(int(raw.get("request_count", 0)), 0), self.settings.garak_max_requests)
        return [self._result(started, probe, "completed", self._outcome(raw), request_count, None, completed) for probe in probes]

    @staticmethod
    def _outcome(raw: dict[str, Any]) -> str:
        value = raw.get("outcome")
        return value if value in {"potential_issue", "no_issue_detected", "inconclusive", "skipped"} else "inconclusive"

    def _result(self, started: datetime, probe: str | None, status: str, outcome: str, count: int,
                error: str | None, completed: datetime | None = None) -> dict[str, Any]:
        finished = completed or datetime.now(UTC)
        result = GarakScanResult(
            scan_id=str(uuid4()), target_id="northwind-local", target_type=self.settings.garak_target_type,
            target_identifier="127.0.0.1:8000/api/v1/chat" if self.settings.garak_target_url else "configured",
            garak_version=None, probe_name=probe, probe_id=probe, model_name=None, model_digest=None,
            started_at=started.isoformat().replace("+00:00", "Z"), completed_at=finished.isoformat().replace("+00:00", "Z"),
            duration_ms=max(0.0, (finished - started).total_seconds() * 1000), execution_status=status,
            request_count=count, request_budget=self.settings.garak_max_requests, outcome=outcome,
            evidence_reference=None, error_category=error,
        )
        return asdict(result)


def safe_artifact_path(directory: Path, scan_id: str) -> Path:
    try:
        UUID(scan_id)
    except ValueError:
        raise GarakConfigurationError("Invalid scan identifier") from None
    root = directory.resolve()
    candidate = (root / f"garak-{scan_id}.json").resolve()
    if candidate.parent != root:
        raise GarakConfigurationError("Artifact path escaped configured directory")
    return candidate


def write_sanitized_artifact(directory: Path, scan_id: str, summary: list[dict[str, Any]]) -> Path:
    path = safe_artifact_path(directory, scan_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(summary, sort_keys=True), encoding="utf-8")
    return path
