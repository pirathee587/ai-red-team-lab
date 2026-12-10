from fastapi import APIRouter, Request

from app.schemas.health import HealthResponse, ReadinessResponse

router = APIRouter()


@router.get("/health", response_model=HealthResponse)
def health(request: Request) -> HealthResponse:
    return HealthResponse(status="ok", environment=request.app.state.settings.app_env)


@router.get("/ready", response_model=ReadinessResponse)
def readiness() -> ReadinessResponse:
    """Report API-process readiness without claiming external dependency health."""
    return ReadinessResponse(status="ready", database="not_checked", ollama="not_checked")
