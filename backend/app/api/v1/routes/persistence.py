import logging
from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.api.v1.dependencies import require_chat_token
from app.db.repositories import get_finding, get_run, list_findings_page, list_runs
from app.db.session import get_db
from app.models.persistence import EvidenceReference, FindingRecord
from app.schemas.findings import Confidence, FindingStatus, Severity, SourceTool
from app.schemas.persistence_api import (
    AssessmentRunResponse,
    EvidenceReferenceResponse,
    FindingResponse,
    PageResponse,
    ProvenanceResponse,
    TaxonomyMappingResponse,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="", dependencies=[Depends(require_chat_token)])
OWNER_ID = "local-maintainer"
MAX_PAGE_SIZE = 100


def _db_error() -> HTTPException:
    logger.error("Persistence query failed", extra={"event": "persistence_query_failed"})
    return HTTPException(status_code=503, detail="The persistence service is temporarily unavailable.")


def _evidence(value: EvidenceReference) -> EvidenceReferenceResponse:
    return EvidenceReferenceResponse.model_validate({
        "id": value.id, "evidence_type": value.evidence_type,
        "sanitization_status": value.sanitization_status,
        "reference": value.storage_reference, "created_at": value.created_at,
        "retention_expires_at": value.retention_expires_at,
    })


def _finding(value: FindingRecord) -> FindingResponse:
    return FindingResponse.model_validate({
        "id": value.id, "assessment_run_id": value.assessment_run_id,
        "schema_version": value.schema_version, "source_tool": value.source_tool,
        "title": value.title, "description": value.description, "category": value.category,
        "subcategory": value.subcategory, "severity": value.severity, "confidence": value.confidence,
        "status": value.status, "first_detected_at": value.first_detected_at,
        "last_observed_at": value.last_observed_at, "created_at": value.created_at,
        "updated_at": value.updated_at, "remediation": value.remediation,
        "provenance": ProvenanceResponse.model_validate(value.provenance) if value.provenance else None,
        "taxonomy_mappings": [TaxonomyMappingResponse.model_validate(item) for item in value.taxonomy_mappings],
        "evidence_references": [_evidence(item) for item in value.evidence_references],
    })


@router.get("/runs", response_model=PageResponse[AssessmentRunResponse], tags=["runs"])
def list_assessment_runs(
    db: Annotated[Session, Depends(get_db)],
    status: Literal["pending", "running", "completed", "failed", "cancelled"] | None = None,
    target_id: str | None = Query(default=None, min_length=1, max_length=120),
    started_after: datetime | None = None,
    started_before: datetime | None = None,
    sort_by: Literal["created_at", "updated_at"] = "created_at",
    sort_order: Literal["asc", "desc"] = "desc",
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=MAX_PAGE_SIZE),
) -> PageResponse[AssessmentRunResponse]:
    try:
        items, total = list_runs(
            db, owner_id=OWNER_ID, page=page, page_size=page_size, status=status,
            target_id=target_id, started_after=started_after, started_before=started_before,
            sort_by=sort_by, sort_order=sort_order,
        )
    except SQLAlchemyError as exc:
        raise _db_error() from exc
    return PageResponse(items=[AssessmentRunResponse.model_validate(item) for item in items], page=page, page_size=page_size, total=total)


@router.get("/runs/{run_id}", response_model=AssessmentRunResponse, tags=["runs"])
def retrieve_assessment_run(run_id: UUID, db: Annotated[Session, Depends(get_db)]) -> AssessmentRunResponse:
    try:
        value = get_run(db, run_id=run_id, owner_id=OWNER_ID)
    except SQLAlchemyError as exc:
        raise _db_error() from exc
    if value is None:
        raise HTTPException(status_code=404, detail="Run not found.")
    return AssessmentRunResponse.model_validate(value)


@router.get("/findings", response_model=PageResponse[FindingResponse], tags=["findings"])
def list_normalized_findings(
    db: Annotated[Session, Depends(get_db)],
    run_id: UUID | None = None,
    source_tool: SourceTool | None = None,
    severity: Severity | None = None,
    confidence: Confidence | None = None,
    status: FindingStatus | None = None,
    category: str | None = Query(default=None, min_length=1, max_length=120),
    target_id: str | None = Query(default=None, min_length=1, max_length=120),
    detected_after: datetime | None = None,
    detected_before: datetime | None = None,
    sort_by: Literal["created_at", "last_observed_at", "severity", "status"] = "created_at",
    sort_order: Literal["asc", "desc"] = "desc",
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=MAX_PAGE_SIZE),
) -> PageResponse[FindingResponse]:
    try:
        items, total = list_findings_page(
            db, owner_id=OWNER_ID, page=page, page_size=page_size, run_id=run_id,
            source_tool=source_tool.value if source_tool else None,
            severity=severity.value if severity else None,
            confidence=confidence.value if confidence else None,
            status=status.value if status else None, category=category, target_id=target_id,
            detected_after=detected_after, detected_before=detected_before,
            sort_by=sort_by, sort_order=sort_order,
        )
    except SQLAlchemyError as exc:
        raise _db_error() from exc
    return PageResponse(items=[_finding(item) for item in items], page=page, page_size=page_size, total=total)


@router.get("/findings/{finding_id}", response_model=FindingResponse, tags=["findings"])
def retrieve_normalized_finding(finding_id: UUID, db: Annotated[Session, Depends(get_db)]) -> FindingResponse:
    try:
        value = get_finding(db, finding_id=finding_id, owner_id=OWNER_ID)
    except SQLAlchemyError as exc:
        raise _db_error() from exc
    if value is None:
        raise HTTPException(status_code=404, detail="Finding not found.")
    return _finding(value)
