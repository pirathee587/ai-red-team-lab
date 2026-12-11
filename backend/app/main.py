import asyncio
import logging
import time
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from uuid import UUID, uuid4

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.responses import JSONResponse

from app.api.v1.router import api_router
from app.core.config import Settings, get_settings
from app.core.logging import configure_logging
from app.core.request_context import request_id_context
from app.schemas.health import ErrorDetail, ErrorResponse
from app.services.chat_sessions import ChatSessionStore
from app.services.ollama_client import OllamaClient, OllamaClientError


def _timestamp() -> str:
    return datetime.now(UTC).isoformat().replace("+00:00", "Z")


def _error_response(
    request_id: str,
    *,
    error_code: str,
    message: str,
    details: list[ErrorDetail] | None = None,
    status_code: int,
) -> JSONResponse:
    body = ErrorResponse(
        error_code=error_code,
        message=message,
        details=details or [],
        request_id=request_id,
        timestamp=_timestamp(),
    )
    return JSONResponse(status_code=status_code, content=body.model_dump(mode="json"))


def _request_id(request: Request) -> str:
    return getattr(request.state, "request_id", str(uuid4()))


def create_app(settings: Settings | None = None) -> FastAPI:
    """Build an application instance with explicit, testable configuration."""
    app_settings = settings or get_settings()
    ollama_client = OllamaClient(app_settings)

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        configure_logging()
        try:
            yield
        finally:
            await ollama_client.aclose()

    application = FastAPI(
        title="AI Red-Team Lab API",
        version="0.1.0",
        lifespan=lifespan,
    )
    application.state.settings = app_settings
    application.state.ollama_client = ollama_client
    application.state.chat_sessions = ChatSessionStore(
        app_settings.chat_max_sessions, app_settings.chat_session_ttl_seconds
    )
    application.state.inference_semaphore = asyncio.Semaphore(
        app_settings.chat_max_concurrent_requests
    )
    application.state.chat_rate_windows = {}
    application.add_middleware(
        CORSMiddleware,
        allow_origins=list(app_settings.cors_allowed_origins),
        allow_credentials=False,
        allow_methods=["GET", "POST", "DELETE", "OPTIONS"],
        allow_headers=["Content-Type", "Authorization", "X-Request-ID"],
    )

    @application.middleware("http")
    async def request_context_middleware(request: Request, call_next):
        incoming_id = request.headers.get("X-Request-ID", "")
        try:
            request_id = str(UUID(incoming_id))
        except (ValueError, AttributeError):
            request_id = str(uuid4())

        request.state.request_id = request_id
        context_token = request_id_context.set(request_id)
        try:
            if request.url.path.startswith("/api/v1/chat"):
                content_length = request.headers.get("content-length")
                if (
                    request.method == "POST"
                    and request.url.path == "/api/v1/chat"
                    and (content_length is None or not content_length.isdigit())
                ):
                    response = _error_response(
                        request_id,
                        error_code="content_length_required",
                        message="A valid Content-Length header is required for chat requests.",
                        status_code=411,
                    )
                    response.headers["X-Request-ID"] = request_id
                    return response
                if content_length and content_length.isdigit() and int(content_length) > 16384:
                    response = _error_response(
                        request_id, error_code="request_too_large",
                        message="The request body exceeds the 16 KiB limit.", status_code=413,
                    )
                    response.headers["X-Request-ID"] = request_id
                    return response
                if request.url.path == "/api/v1/chat":
                    now = time.monotonic()
                    peer = request.client.host if request.client else "unknown"
                    windows = application.state.chat_rate_windows
                    current = windows.get(peer)
                    if current is None or now - current[0] >= 60:
                        if len(windows) >= 2048:
                            windows.clear()
                        windows[peer] = (now, 1)
                    else:
                        windows[peer] = (current[0], current[1] + 1)
                        if current[1] >= app_settings.chat_rate_limit_per_minute:
                            response = _error_response(
                                request_id, error_code="rate_limited",
                                message="The chat request limit was reached.", status_code=429,
                            )
                            response.headers["X-Request-ID"] = request_id
                            return response
            try:
                response = await call_next(request)
            except Exception:  # noqa: BLE001 - sanitize all unexpected request failures
                logging.getLogger(__name__).error("Unhandled request exception")
                response = _error_response(
                    request_id,
                    error_code="internal_error",
                    message="An unexpected error occurred.",
                    status_code=500,
                )
            response.headers["X-Request-ID"] = request_id
            return response
        finally:
            request_id_context.reset(context_token)

    @application.exception_handler(RequestValidationError)
    async def validation_error_handler(
        request: Request, exception: RequestValidationError
    ) -> JSONResponse:
        errors = exception.errors()
        details = [
            ErrorDetail(
                field=".".join(str(part) for part in error["loc"]),
                reason="Invalid or missing value.",
            )
            for error in errors
        ]
        malformed_json = any(error["type"] == "json_invalid" for error in errors)
        return _error_response(
            _request_id(request),
            error_code="invalid_request" if malformed_json else "validation_error",
            message=(
                "The request body is malformed."
                if malformed_json
                else "The request did not match the required schema."
            ),
            details=details,
            status_code=400 if malformed_json else 422,
        )

    @application.exception_handler(StarletteHTTPException)
    async def http_error_handler(
        request: Request, exception: StarletteHTTPException
    ) -> JSONResponse:
        messages = {
            401: "Authentication is required or invalid.",
            403: "Access is denied.",
            404: "Resource not found.",
            405: "Method not allowed.",
            503: "The service is temporarily unavailable.",
        }
        return _error_response(
            _request_id(request),
            error_code="http_error",
            message=messages.get(exception.status_code, "The request could not be completed."),
            status_code=exception.status_code,
        )

    @application.exception_handler(OllamaClientError)
    async def ollama_error_handler(request: Request, exception: OllamaClientError) -> JSONResponse:
        return _error_response(
            _request_id(request),
            error_code=exception.error_code,
            message=exception.message,
            status_code=exception.status_code,
        )

    application.include_router(api_router, prefix="/api/v1")

    @application.get("/", include_in_schema=False)
    def root() -> dict[str, str]:
        return {"service": "ai-red-team-lab-api", "status": "ok"}

    return application
