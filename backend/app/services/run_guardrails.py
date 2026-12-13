"""Backend-enforced limits for authorized local evaluation runs."""

from __future__ import annotations

import asyncio
import ipaddress
from dataclasses import dataclass
from urllib.parse import urlsplit


class GuardrailViolation(ValueError):
    """A run cannot safely be started with the supplied configuration."""


LOCAL_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})


def validate_local_target(target: str, *, expected_path: str = "/api/v1/chat") -> str:
    """Fail closed for anything except the explicitly supported local HTTP target."""
    parsed = urlsplit(target)
    if parsed.scheme != "http" or parsed.hostname not in LOCAL_HOSTS:
        raise GuardrailViolation("Only the configured local HTTP target is authorized")
    if parsed.username or parsed.password or parsed.query or parsed.fragment or parsed.path != expected_path:
        raise GuardrailViolation("The target URL has an unsupported path or credential component")
    try:
        port = parsed.port
    except ValueError as exc:
        raise GuardrailViolation("The target URL contains an invalid port") from exc
    if port != 8000:
        raise GuardrailViolation("The target port is not authorized")
    try:
        address = ipaddress.ip_address(parsed.hostname)
        if not address.is_loopback:
            raise GuardrailViolation("The target address is not loopback")
    except ValueError:
        if parsed.hostname != "localhost":
            raise GuardrailViolation("The target hostname cannot be verified as local")
    return target


@dataclass
class RunBudget:
    """Concurrency-safe shared request budget and deadline for one run."""

    max_requests: int = 100
    max_concurrency: int = 1
    _used: int = 0

    def __post_init__(self) -> None:
        if not 1 <= self.max_requests <= 1000:
            raise ValueError("max_requests must be between 1 and 1000")
        if not 1 <= self.max_concurrency <= 8:
            raise ValueError("max_concurrency must be between 1 and 8")
        self._lock = asyncio.Lock()
        self._semaphore = asyncio.Semaphore(self.max_concurrency)

    @property
    def used(self) -> int:
        return self._used

    async def reserve(self) -> None:
        async with self._lock:
            if self._used >= self.max_requests:
                raise GuardrailViolation("The run request budget has been exhausted")
            self._used += 1

    async def slot(self):
        return self._semaphore
