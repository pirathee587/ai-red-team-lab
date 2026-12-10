import hmac
from typing import Annotated

from fastapi import Depends, Header, HTTPException, Request

from app.core.config import Settings
from app.services.ollama_client import OllamaClient


def get_ollama_client(request: Request) -> OllamaClient:
    return request.app.state.ollama_client


def get_settings(request: Request) -> Settings:
    return request.app.state.settings


def require_chat_token(
    settings: Annotated[Settings, Depends(get_settings)],
    authorization: Annotated[str | None, Header()] = None,
) -> None:
    expected = settings.api_access_token
    if expected is None or not expected.get_secret_value().strip():
        raise HTTPException(status_code=503, detail="Chat access is not configured.")
    if authorization is None:
        raise HTTPException(status_code=401, detail="Authentication is required.")
    scheme, separator, supplied = authorization.partition(" ")
    if (
        not separator
        or scheme.lower() != "bearer"
        or not hmac.compare_digest(supplied, expected.get_secret_value())
    ):
        raise HTTPException(status_code=401, detail="Authentication is invalid.")
