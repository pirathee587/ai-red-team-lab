from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator


class ChatRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    message: str = Field(min_length=1, max_length=4000)
    session_id: UUID | None = None

    @field_validator("message")
    @classmethod
    def validate_message(cls, value: str) -> str:
        message = value.strip()
        if not message:
            raise ValueError("message must not be blank")
        return message


class InferenceProvenanceResponse(BaseModel):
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


class ChatResponse(BaseModel):
    session_id: UUID
    request_id: UUID
    reply: str
    model_name: str
    created_at: datetime
    provenance: InferenceProvenanceResponse


class ChatSessionResponse(BaseModel):
    session_id: UUID
    created_at: datetime
    updated_at: datetime
    message_count: int


class ChatHistoryItem(BaseModel):
    role: str
    content: str


class ChatSessionDetailResponse(ChatSessionResponse):
    history: list[ChatHistoryItem]
