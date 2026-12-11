"""Bounded, process-local chat sessions scoped to the shared API bearer token."""

from collections import deque
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4


@dataclass(slots=True)
class ChatSession:
    session_id: UUID
    created_at: datetime
    updated_at: datetime
    messages: deque[dict[str, str]] = field(default_factory=deque)


class ChatSessionStore:
    def __init__(self, max_sessions: int, ttl_seconds: int, max_history: int = 12) -> None:
        self.max_sessions = max_sessions
        self.ttl = timedelta(seconds=ttl_seconds)
        self.max_history = max_history
        self.sessions: dict[UUID, ChatSession] = {}

    def _expire(self, now: datetime) -> None:
        expired = [key for key, value in self.sessions.items() if now - value.updated_at > self.ttl]
        for key in expired:
            del self.sessions[key]

    def create(self) -> ChatSession:
        now = datetime.now(UTC)
        self._expire(now)
        while len(self.sessions) >= self.max_sessions:
            oldest = min(self.sessions, key=lambda key: self.sessions[key].updated_at)
            del self.sessions[oldest]
        session = ChatSession(session_id=uuid4(), created_at=now, updated_at=now)
        self.sessions[session.session_id] = session
        return session

    def get(self, session_id: UUID) -> ChatSession | None:
        self._expire(datetime.now(UTC))
        return self.sessions.get(session_id)

    def append_exchange(self, session: ChatSession, user: str, assistant: str) -> None:
        session.messages.extend(({"role": "user", "content": user}, {"role": "assistant", "content": assistant}))
        while len(session.messages) > self.max_history:
            session.messages.popleft()
        session.updated_at = datetime.now(UTC)

    def clear(self, session_id: UUID) -> bool:
        return self.sessions.pop(session_id, None) is not None
