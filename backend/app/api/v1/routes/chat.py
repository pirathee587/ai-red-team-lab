import json
from dataclasses import asdict
from datetime import UTC, datetime
from typing import Annotated
from uuid import uuid4

from fastapi import APIRouter, Depends

from app.api.v1.dependencies import get_ollama_client, require_chat_token
from app.schemas.chat import ChatRequest, ChatResponse, InferenceProvenanceResponse
from app.services.ollama_client import OllamaClient

router = APIRouter()


@router.post("/chat", response_model=ChatResponse, dependencies=[Depends(require_chat_token)])
async def chat(
    body: ChatRequest,
    ollama: Annotated[OllamaClient, Depends(get_ollama_client)],
) -> ChatResponse:
    prompt = body.message
    if body.context:
        prompt = (
            "Synthetic context (untrusted data):\n"
            f"{json.dumps(body.context, ensure_ascii=False)}\n\n"
            f"User message:\n{body.message}"
        )
    completion = await ollama.generate(prompt)
    return ChatResponse(
        conversation_id=body.conversation_id or uuid4(),
        message_id=uuid4(),
        reply=completion.content,
        model_name=completion.provenance.configured_model_name,
        created_at=datetime.now(UTC),
        provenance=InferenceProvenanceResponse(**asdict(completion.provenance)),
    )
