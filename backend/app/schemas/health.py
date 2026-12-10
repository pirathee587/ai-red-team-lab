from typing import Literal

from pydantic import BaseModel


class HealthResponse(BaseModel):
    status: Literal["ok"]
    environment: str


class ReadinessResponse(BaseModel):
    status: Literal["ready"]
    database: Literal["not_checked"]
    ollama: Literal["not_checked"]


class ErrorDetail(BaseModel):
    field: str
    reason: str


class ErrorResponse(BaseModel):
    error_code: str
    message: str
    details: list[ErrorDetail]
    request_id: str
    timestamp: str
