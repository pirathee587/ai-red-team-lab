import json
import logging
import re
from datetime import UTC, datetime

from app.core.request_context import request_id_context

_SECRET_ASSIGNMENT = re.compile(
    r"(?i)(\b(?:password|passwd|token|api[_-]?key|secret|authorization|"
    r"supabase_database_url)\b\s*[:=]\s*)([^\s,;]+)"
)
_BEARER_TOKEN = re.compile(r"(?i)(\bbearer\s+)[A-Za-z0-9._~+/=-]+")
_DATABASE_PASSWORD = re.compile(r"(?i)(postgres(?:ql)?(?:\+[a-z0-9_]+)?://[^:/@\s]+:)[^@\s]+(@)")


def redact_sensitive_values(value: str) -> str:
    value = _BEARER_TOKEN.sub(r"\1[REDACTED]", value)
    value = _SECRET_ASSIGNMENT.sub(r"\1[REDACTED]", value)
    return _DATABASE_PASSWORD.sub(r"\1[REDACTED]\2", value)


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, object] = {
            "timestamp": datetime.now(UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": redact_sensitive_values(record.getMessage()),
        }
        request_id = request_id_context.get()
        if request_id:
            payload["request_id"] = request_id
        for field in ("event", "model", "status", "duration_ms", "retry_count", "error_category"):
            value = getattr(record, field, None)
            if isinstance(value, (str, int, float)):
                payload[field] = (
                    redact_sensitive_values(str(value)) if isinstance(value, str) else value
                )
        return json.dumps(payload, ensure_ascii=False)


def configure_logging() -> None:
    handler = logging.StreamHandler()
    handler.setFormatter(JsonFormatter())
    root = logging.getLogger()
    root.handlers = [handler]
    root.setLevel(logging.INFO)
