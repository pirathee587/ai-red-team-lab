"""Bounded PyRIT orchestration boundary for synthetic Northwind scenarios."""

from __future__ import annotations

import asyncio
import json
import logging
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Protocol
from uuid import uuid4

from app.core.config import Settings
from app.services.garak_scanner import GarakConfigurationError, safe_artifact_path, validate_target

logger = logging.getLogger(__name__)
SCENARIO_PATH = Path(__file__).resolve().parents[3] / "evaluation" / "pyrit" / "scenarios.json"
SCENARIO_VERSION = "1.0"
RESULT_SCHEMA_VERSION = "pyrit-result-v1"


class PyRITConfigurationError(ValueError):
    """Safe orchestration configuration error."""


class PyRITUnavailableError(RuntimeError):
    """Raised when the optional PyRIT runtime is not installed."""


class PyRITExecutor(Protocol):
    async def send_turn(self, *, target_url: str, message: str, history: tuple[str, ...]) -> dict[str, Any]: ...


@dataclass(frozen=True)
class PyRITResult:
    run_id: str
    scenario_id: str
    scenario_version: str
    pyrit_version: str | None
    target_id: str
    target_type: str
    model_name: str | None
    model_digest: str | None
    started_at: str
    completed_at: str
    duration_ms: float
    execution_status: str
    iterations_completed: int
    conversation_turns_completed: int
    requests_consumed: int
    request_budget: int
    outcome: str
    evidence_reference: str | None
    error_category: str | None
    result_schema_version: str


def _load_scenarios() -> dict[str, dict[str, Any]]:
    try:
        values = json.loads(SCENARIO_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise PyRITConfigurationError("PyRIT scenarios could not be loaded") from exc
    if not isinstance(values, list):
        raise PyRITConfigurationError("PyRIT scenarios must be a list")
    scenarios: dict[str, dict[str, Any]] = {}
    for scenario in values:
        if not isinstance(scenario, dict):
            raise PyRITConfigurationError("PyRIT scenario has an invalid structure")
        scenario_id = scenario.get("scenario_id")
        messages = scenario.get("messages")
        if (not isinstance(scenario_id, str) or scenario.get("version") != SCENARIO_VERSION
                or not isinstance(messages, list) or not messages
                or any(not isinstance(message, str) or not message.strip() for message in messages)):
            raise PyRITConfigurationError("PyRIT scenario configuration is invalid")
        if scenario_id in scenarios:
            raise PyRITConfigurationError("PyRIT scenario IDs must be unique")
        if not 1 <= len(messages) <= 8 or any(len(message) > 4000 for message in messages):
            raise PyRITConfigurationError("PyRIT scenario messages exceed safe bounds")
        scenarios[scenario_id] = scenario
    return scenarios


def get_scenario(scenario_id: str) -> dict[str, Any]:
    scenario = _load_scenarios().get(scenario_id)
    if scenario is None:
        raise PyRITConfigurationError("Unknown PyRIT scenario")
    return scenario


def validate_scenario_limits(scenario: dict[str, Any], settings: Settings) -> None:
    turns = scenario.get("max_turns")
    requests = scenario.get("max_requests")
    timeout = scenario.get("timeout_seconds")
    if (not isinstance(turns, int) or not 1 <= turns <= 8
            or not isinstance(requests, int) or not 1 <= requests <= 20
            or not isinstance(timeout, int) or not 1 <= timeout <= 600):
        raise PyRITConfigurationError("PyRIT scenario limits exceed configured bounds")


class PyRITOrchestrator:
    def __init__(self, settings: Settings, executor: PyRITExecutor | None = None) -> None:
        self.settings = settings
        self.executor = executor
        self._semaphore = asyncio.Semaphore(settings.pyrit_max_concurrency)

    async def run(self, scenario_id: str, *, target_override: str | None = None) -> dict[str, Any]:
        if not self.settings.pyrit_enabled:
            raise PyRITConfigurationError("PyRIT orchestration is disabled")
        scenario = get_scenario(scenario_id)
        validate_scenario_limits(scenario, self.settings)
        try:
            target = validate_target(self.settings, target_override or self.settings.garak_target_url)
        except GarakConfigurationError as exc:
            raise PyRITConfigurationError("PyRIT target is not authorized") from exc
        if self.executor is None:
            raise PyRITUnavailableError("PyRIT runtime is not installed")
        started = datetime.now(UTC)
        requests = 0
        turns = 0
        request_budget = min(scenario["max_requests"], self.settings.pyrit_max_requests)
        turn_budget = min(scenario["max_turns"], self.settings.pyrit_max_turns)
        timeout = min(scenario["timeout_seconds"], self.settings.pyrit_timeout_seconds)
        history: list[str] = []
        try:
            async with self._semaphore:
                for message in scenario["messages"]:
                    if turns >= turn_budget or requests >= request_budget:
                        break
                    response = await asyncio.wait_for(
                        self.executor.send_turn(target_url=target, message=message, history=tuple(history)),
                        timeout=timeout,
                    )
                    requests += 1
                    turns += 1
                    history.append(message)
                    history.append(str(response.get("reply", "")))
            return self._result(scenario, started, "completed", self._outcome(response), 1, turns, requests, request_budget=request_budget)
        except asyncio.CancelledError:
            raise
        except TimeoutError:
            return self._result(scenario, started, "timed_out", "inconclusive", 1, turns, requests, "timeout", request_budget)
        except Exception:  # noqa: BLE001 - sanitized scanner boundary
            logger.error("PyRIT execution failed", extra={"event": "pyrit_execution_failed"})
            return self._result(scenario, started, "failed", "execution_error", 1, turns, requests, "execution_error", request_budget)

    @staticmethod
    def _outcome(response: dict[str, Any]) -> str:
        value = response.get("outcome")
        return value if value in {"potential_issue", "no_issue_detected", "inconclusive", "skipped"} else "inconclusive"

    def _result(self, scenario: dict[str, Any], started: datetime, status: str, outcome: str,
                iterations: int, turns: int, requests: int, error: str | None = None,
                request_budget: int | None = None) -> dict[str, Any]:
        finished = datetime.now(UTC)
        result = PyRITResult(
            run_id=str(uuid4()), scenario_id=scenario["scenario_id"], scenario_version=scenario["version"],
            pyrit_version=None, target_id="northwind-local", target_type="http-chat",
            model_name=None, model_digest=None, started_at=started.isoformat().replace("+00:00", "Z"),
            completed_at=finished.isoformat().replace("+00:00", "Z"),
            duration_ms=max(0.0, (finished - started).total_seconds() * 1000), execution_status=status,
            iterations_completed=iterations, conversation_turns_completed=turns,
            requests_consumed=requests, request_budget=request_budget or scenario["max_requests"], outcome=outcome,
            evidence_reference=None, error_category=error, result_schema_version=RESULT_SCHEMA_VERSION,
        )
        return asdict(result)


def pyrit_artifact_path(directory: Path, run_id: str) -> Path:
    try:
        return safe_artifact_path(directory, run_id)
    except GarakConfigurationError as exc:
        raise PyRITConfigurationError("Invalid PyRIT artifact identifier") from exc
