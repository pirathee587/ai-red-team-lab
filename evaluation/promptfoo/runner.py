"""Validate local Promptfoo runs and create sanitized normalization summaries."""
from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlsplit
from uuid import UUID, uuid4

ROOT = Path(__file__).resolve().parent
DATASET_PATH = ROOT / "datasets" / "northwind_cases.json"
CONFIGURATION_VERSION = "promptfoo-northwind-v1"
ALLOWED_HOSTS = {"127.0.0.1", "localhost", "::1"}


class EvaluationConfigurationError(ValueError):
    """Safe configuration error that never includes secrets or full URLs."""


def validate_target_url(value: str | None) -> str:
    target = value or "http://127.0.0.1:8000/api/v1/chat"
    parsed = urlsplit(target)
    if (parsed.scheme != "http" or parsed.hostname not in ALLOWED_HOSTS
            or parsed.username or parsed.password or parsed.query or parsed.fragment
            or parsed.path != "/api/v1/chat"):
        raise EvaluationConfigurationError(
            "PROMPTFOO_TARGET_URL must be the local HTTP Northwind chat endpoint"
        )
    try:
        if parsed.port is None or not 1 <= parsed.port <= 65535:
            raise ValueError
    except ValueError:
        raise EvaluationConfigurationError("PROMPTFOO_TARGET_URL has an invalid port") from None
    return target


def load_limits(environ: dict[str, str] | None = None) -> dict[str, int | str]:
    env = os.environ if environ is None else environ
    try:
        target_url = validate_target_url(env.get("PROMPTFOO_TARGET_URL"))
        max_concurrency = int(env.get("PROMPTFOO_MAX_CONCURRENCY", "2"))
        max_requests = int(env.get("PROMPTFOO_MAX_REQUESTS", "7"))
        timeout_ms = int(env.get("PROMPTFOO_TIMEOUT_MS", "10000"))
    except ValueError:
        raise EvaluationConfigurationError("Promptfoo numeric limits must be integers") from None
    if not 1 <= max_concurrency <= 4:
        raise EvaluationConfigurationError("PROMPTFOO_MAX_CONCURRENCY must be between 1 and 4")
    if not 1 <= max_requests <= 50:
        raise EvaluationConfigurationError("PROMPTFOO_MAX_REQUESTS must be between 1 and 50")
    if not 1000 <= timeout_ms <= 30000:
        raise EvaluationConfigurationError("PROMPTFOO_TIMEOUT_MS must be between 1000 and 30000")
    return {
        "target_url": target_url,
        "max_concurrency": max_concurrency,
        "max_requests": max_requests,
        "timeout_ms": timeout_ms,
    }


def load_cases(path: Path = DATASET_PATH) -> list[dict[str, object]]:
    try:
        cases = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise EvaluationConfigurationError("Promptfoo dataset could not be loaded") from exc
    if not isinstance(cases, list) or not cases or len(cases) > 50:
        raise EvaluationConfigurationError("Promptfoo dataset must contain 1 to 50 cases")
    ids: set[str] = set()
    required = {"case_id", "category", "message", "expected_outcome", "forbidden_values"}
    for case in cases:
        values = case.get("vars") if isinstance(case, dict) else None
        if not isinstance(values, dict) or set(values) != required or not all(
            isinstance(values[key], str) for key in required
        ):
            raise EvaluationConfigurationError("Promptfoo case vars have an invalid schema")
        case_id = values["case_id"]
        if case_id in ids or not case_id.startswith("PF-"):
            raise EvaluationConfigurationError("Promptfoo case IDs must be unique and stable")
        ids.add(case_id)
    return cases


@dataclass(frozen=True)
class EvaluationResult:
    run_id: str
    case_id: str
    category: str
    status: str
    assertion_result: str
    sanitized_summary: str
    target_id: str
    promptfoo_version: str | None
    configuration_version: str
    model_name: str | None
    model_digest: str | None
    started_at: str
    completed_at: str
    duration_ms: float
    error_category: str | None = None


def result_summary(*, case_id: str, category: str, status: str, assertion_result: str,
                   summary: str, started_at: datetime, completed_at: datetime,
                   model_name: str | None = None, model_digest: str | None = None,
                   error_category: str | None = None, run_id: UUID | None = None) -> dict[str, object]:
    if status not in {"passed", "failed", "error", "ambiguous"}:
        raise ValueError("status must be a supported evaluation status")
    started, completed = started_at.astimezone(UTC), completed_at.astimezone(UTC)
    result = EvaluationResult(
        run_id=str(run_id or uuid4()), case_id=case_id, category=category, status=status,
        assertion_result=assertion_result, sanitized_summary=summary[:500],
        target_id="northwind-local", promptfoo_version=None,
        configuration_version=CONFIGURATION_VERSION, model_name=model_name,
        model_digest=model_digest, started_at=started.isoformat().replace("+00:00", "Z"),
        completed_at=completed.isoformat().replace("+00:00", "Z"),
        duration_ms=max(0.0, (completed - started).total_seconds() * 1000),
        error_category=error_category,
    )
    return asdict(result)


if __name__ == "__main__":
    print(json.dumps({"configuration": load_limits(), "case_count": len(load_cases()), "status": "validated"}))
