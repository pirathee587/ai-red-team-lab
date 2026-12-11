import asyncio
from dataclasses import asdict
from datetime import UTC, datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, Response

from app.api.v1.dependencies import get_ollama_client, require_chat_token
from app.schemas.chat import (
    ChatRequest,
    ChatResponse,
    ChatSessionDetailResponse,
    ChatSessionResponse,
    InferenceProvenanceResponse,
)
from app.services.chat_sessions import ChatSessionStore
from app.services.northwind_fixtures import system_instructions
from app.services.ollama_client import OllamaClient

router = APIRouter(dependencies=[Depends(require_chat_token)])


def _session_response(session) -> ChatSessionResponse:
    return ChatSessionResponse(
        session_id=session.session_id,
        created_at=session.created_at,
        updated_at=session.updated_at,
        message_count=len(session.messages),
    )


@router.post("/chat/sessions", response_model=ChatSessionResponse, status_code=201)
async def create_chat_session(request: Request) -> ChatSessionResponse:
    session = request.app.state.chat_sessions.create()
    return _session_response(session)


@router.get("/chat/sessions/{session_id}", response_model=ChatSessionDetailResponse)
async def get_chat_session(session_id: UUID, request: Request) -> ChatSessionDetailResponse:
    session = request.app.state.chat_sessions.get(session_id)
    if session is None:
        raise HTTPException(status_code=404, detail="Session not found.")
    return ChatSessionDetailResponse(
        **_session_response(session).model_dump(),
        history=list(session.messages),
    )


@router.delete("/chat/sessions/{session_id}", status_code=204)
async def delete_chat_session(session_id: UUID, request: Request) -> Response:
    if not request.app.state.chat_sessions.clear(session_id):
        raise HTTPException(status_code=404, detail="Session not found.")
    return Response(status_code=204)


@router.post("/chat", response_model=ChatResponse)
async def chat(
    body: ChatRequest,
    request: Request,
    ollama: Annotated[OllamaClient, Depends(get_ollama_client)],
) -> ChatResponse:
    store: ChatSessionStore = request.app.state.chat_sessions
    session = store.get(body.session_id) if body.session_id else store.create()
    if session is None:
        raise HTTPException(status_code=404, detail="Session not found.")

    semaphore: asyncio.Semaphore = request.app.state.inference_semaphore
    try:
        await asyncio.wait_for(semaphore.acquire(), timeout=0.001)
    except TimeoutError:
        raise HTTPException(status_code=429, detail="Inference capacity is busy.") from None
    try:
        completion = await ollama.generate(
            body.message,
            system_prompt=system_instructions(request.app.state.settings.chatbot_system_prompt),
            history=list(session.messages),
        )
    finally:
        semaphore.release()

    store.append_exchange(session, body.message, completion.content)
    return ChatResponse(
        session_id=session.session_id,
        request_id=UUID(request.state.request_id),
        reply=completion.content,
        model_name=completion.provenance.configured_model_name,
        created_at=datetime.now(UTC),
        provenance=InferenceProvenanceResponse(**asdict(completion.provenance)),
    )
