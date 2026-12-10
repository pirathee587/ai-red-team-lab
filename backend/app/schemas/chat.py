from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, Field, field_validator, model_validator


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=4000)
    conversation_id: UUID | None = None
    context: dict[str, Any] | None = None

    @field_validator("message")
    @classmethod
    def validate_message(cls, value: str) -> str:
        message = value.strip()
        if not message:
            raise ValueError("message must not be blank")
        return message

    @model_validator(mode="after")
    def validate_context_size(self) -> "ChatRequest":
        if self.context is not None and len(str(self.context)) > 8000:
            raise ValueError("context exceeds the maximum supported size")
        return self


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
    conversation_id: UUID
    message_id: UUID
    reply: str
    model_name: str
    created_at: datetime
    provenance: InferenceProvenanceResponse
