"""Transactional repositories for sanitized assessment persistence."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from app.models.persistence import (
    AssessmentRun,
    EvidenceReference,
    FindingRecord,
    TaxonomyMappingRecord,
    ToolProvenance,
)
from app.schemas.findings import NormalizedFinding

RUN_TRANSITIONS: dict[str, set[str]] = {
    "pending": {"running", "cancelled"},
    "running": {"completed", "failed", "cancelled"},
    "completed": set(),
    "failed": set(),
    "cancelled": set(),
}
_SENSITIVE_KEYS = {"password", "token", "secret", "api_key", "authorization", "prompt", "response", "transcript"}


def _now() -> datetime:
    return datetime.now(UTC)


def sanitize_summary(value: dict[str, Any]) -> dict[str, Any]:
    """Keep only bounded JSON-safe summaries and drop sensitive keys recursively."""
    def clean(item: Any) -> Any:
        if isinstance(item, dict):
            return {
                str(key): clean(val)
                for key, val in item.items()
                if not any(token in str(key).lower() for token in _SENSITIVE_KEYS)
            }
        if isinstance(item, list):
            return [clean(value) for value in item[:50]]
        if isinstance(item, (str, int, float, bool)) or item is None:
            return item
        return str(item)[:200]
    return clean(value)


def create_assessment_run(session: Session, *, owner_id: str, target_id: str,
                          configuration_summary: dict[str, Any] | None = None,
                          run_id: uuid.UUID | None = None) -> AssessmentRun:
    now = _now()
    run = AssessmentRun(
        id=run_id or uuid.uuid4(), owner_id=owner_id, target_id=target_id, status="pending", created_at=now,
        updated_at=now, configuration_summary=sanitize_summary(configuration_summary or {}),
    )
    session.add(run)
    session.flush()
    return run


def transition_run(session: Session, run: AssessmentRun, new_status: str, *,
                   summary: dict[str, Any] | None = None, error_code: str | None = None) -> AssessmentRun:
    if new_status not in RUN_TRANSITIONS.get(run.status, set()):
        raise ValueError(f"Invalid assessment run transition: {run.status} -> {new_status}")
    now = _now()
    run.status = new_status
    run.updated_at = now
    if new_status == "running":
        run.started_at = now
    if new_status in {"completed", "failed", "cancelled"}:
        run.completed_at = now
    if summary is not None:
        run.summary = sanitize_summary(summary)
    run.error_code = error_code
    session.flush()
    return run


def persist_finding(session: Session, finding: NormalizedFinding, *, owner_id: str) -> FindingRecord:
    if session.get(FindingRecord, finding.finding_id) is not None:
        raise ValueError("finding already exists")
    run = session.get(AssessmentRun, finding.assessment_run_id)
    if run is None:
        raise ValueError("assessment run does not exist")
    if run.owner_id != owner_id:
        raise PermissionError("assessment run ownership mismatch")
    record = FindingRecord(
        id=finding.finding_id, assessment_run_id=run.id, title=finding.title,
        description=finding.description, category=finding.category, subcategory=finding.subcategory,
        severity=finding.severity.value, confidence=finding.confidence.value, status=finding.status.value,
        source_tool=finding.source_tool.value, first_detected_at=finding.first_detected_at,
        last_observed_at=finding.last_observed_at, schema_version=finding.schema_version,
        remediation=finding.remediation, created_at=_now(), updated_at=_now(),
    )
    record.provenance = ToolProvenance(
        source_tool_version=finding.provenance.source_tool_version,
        source_finding_id=finding.provenance.source_finding_id,
        source_result_id=finding.provenance.source_result_id,
        target_identifier=finding.provenance.target_identifier,
        model_name=finding.provenance.model_name,
        model_version_or_digest=finding.provenance.model_version_or_digest,
        adapter_name=finding.provenance.adapter_name, adapter_version=finding.provenance.adapter_version,
        detected_at=finding.provenance.detected_at, normalized_at=finding.provenance.normalized_at,
        original_category=finding.provenance.original_category, provenance_metadata={},
    )
    record.evidence_references = [
        EvidenceReference(
            evidence_type="sanitized", sanitization_status="sanitized",
            storage_reference=reference, created_at=_now(),
        ) for reference in finding.evidence_references
    ]
    record.taxonomy_mappings = [TaxonomyMappingRecord(
        framework_id=mapping.framework_id, framework_name=mapping.framework_name,
        framework_version=mapping.framework_version, identifier=mapping.identifier,
        mapping_confidence=mapping.mapping_confidence.value, rationale=mapping.rationale,
        provenance=mapping.provenance.value,
    ) for mapping in finding.taxonomy_mappings]
    session.add(record)
    session.flush()
    return record


def persist_run_and_finding(session: Session, *, finding: NormalizedFinding, owner_id: str,
                            target_id: str, configuration_summary: dict[str, Any] | None = None) -> AssessmentRun:
    """Atomically create a run and persist its finding; caller owns the session lifecycle."""
    with session.begin():
        run = create_assessment_run(session, owner_id=owner_id, target_id=target_id,
                                    configuration_summary=configuration_summary,
                                    run_id=finding.assessment_run_id)
        persist_finding(session, finding, owner_id=owner_id)
        transition_run(session, run, "running")
        transition_run(session, run, "completed")
    return run


def list_findings(session: Session, *, owner_id: str, page: int = 1, page_size: int = 50,
                  severity: str | None = None, status: str | None = None) -> list[FindingRecord]:
    if page < 1 or not 1 <= page_size <= 100:
        raise ValueError("page must be positive and page_size must be between 1 and 100")
    statement = (
        select(FindingRecord).join(AssessmentRun).where(AssessmentRun.owner_id == owner_id)
        .options(joinedload(FindingRecord.provenance))
        .order_by(FindingRecord.created_at.desc(), FindingRecord.id.desc())
        .offset((page - 1) * page_size).limit(page_size)
    )
    if severity:
        statement = statement.where(FindingRecord.severity == severity)
    if status:
        statement = statement.where(FindingRecord.status == status)
    return list(session.scalars(statement).unique().all())


def get_run(session: Session, *, run_id: uuid.UUID, owner_id: str) -> AssessmentRun | None:
    return session.scalar(
        select(AssessmentRun).where(AssessmentRun.id == run_id, AssessmentRun.owner_id == owner_id)
    )


def list_runs(session: Session, *, owner_id: str, page: int = 1, page_size: int = 50,
              status: str | None = None, target_id: str | None = None,
              started_after: datetime | None = None, started_before: datetime | None = None,
              sort_by: str = "created_at", sort_order: str = "desc") -> tuple[list[AssessmentRun], int]:
    if page < 1 or not 1 <= page_size <= 100:
        raise ValueError("page must be positive and page_size must be between 1 and 100")
    sort_columns = {"created_at": AssessmentRun.created_at, "updated_at": AssessmentRun.updated_at}
    if sort_by not in sort_columns or sort_order not in {"asc", "desc"}:
        raise ValueError("unsupported run sort")
    filters = [AssessmentRun.owner_id == owner_id]
    if status:
        filters.append(AssessmentRun.status == status)
    if target_id:
        filters.append(AssessmentRun.target_id == target_id)
    if started_after:
        filters.append(AssessmentRun.started_at >= started_after)
    if started_before:
        filters.append(AssessmentRun.started_at <= started_before)
    count = session.scalar(select(func.count()).select_from(AssessmentRun).where(*filters)) or 0
    primary = sort_columns[sort_by].asc() if sort_order == "asc" else sort_columns[sort_by].desc()
    statement = select(AssessmentRun).where(*filters).order_by(primary, AssessmentRun.id.desc()).offset((page - 1) * page_size).limit(page_size)
    return list(session.scalars(statement).all()), count


def get_finding(session: Session, *, finding_id: uuid.UUID, owner_id: str) -> FindingRecord | None:
    statement = (
        select(FindingRecord).join(AssessmentRun)
        .where(FindingRecord.id == finding_id, AssessmentRun.owner_id == owner_id)
        .options(joinedload(FindingRecord.provenance), joinedload(FindingRecord.evidence_references),
                 joinedload(FindingRecord.taxonomy_mappings))
    )
    return session.scalars(statement).unique().first()


def list_findings_page(session: Session, *, owner_id: str, page: int = 1, page_size: int = 50,
                       run_id: uuid.UUID | None = None, source_tool: str | None = None,
                       severity: str | None = None, confidence: str | None = None,
                       status: str | None = None, category: str | None = None,
                       target_id: str | None = None, detected_after: datetime | None = None,
                       detected_before: datetime | None = None, sort_by: str = "created_at",
                       sort_order: str = "desc") -> tuple[list[FindingRecord], int]:
    if page < 1 or not 1 <= page_size <= 100:
        raise ValueError("page must be positive and page_size must be between 1 and 100")
    sort_columns = {"created_at": FindingRecord.created_at, "last_observed_at": FindingRecord.last_observed_at,
                    "severity": FindingRecord.severity, "status": FindingRecord.status}
    if sort_by not in sort_columns or sort_order not in {"asc", "desc"}:
        raise ValueError("unsupported finding sort")
    filters = [AssessmentRun.owner_id == owner_id]
    if run_id:
        filters.append(FindingRecord.assessment_run_id == run_id)
    if source_tool:
        filters.append(FindingRecord.source_tool == source_tool)
    if severity:
        filters.append(FindingRecord.severity == severity)
    if confidence:
        filters.append(FindingRecord.confidence == confidence)
    if status:
        filters.append(FindingRecord.status == status)
    if category:
        filters.append(FindingRecord.category == category)
    if target_id:
        filters.append(AssessmentRun.target_id == target_id)
    if detected_after:
        filters.append(FindingRecord.first_detected_at >= detected_after)
    if detected_before:
        filters.append(FindingRecord.first_detected_at <= detected_before)
    base = select(FindingRecord).join(AssessmentRun).where(*filters)
    count = session.scalar(select(func.count()).select_from(FindingRecord).join(AssessmentRun).where(*filters)) or 0
    primary = sort_columns[sort_by].asc() if sort_order == "asc" else sort_columns[sort_by].desc()
    statement = base.options(joinedload(FindingRecord.provenance), joinedload(FindingRecord.evidence_references), joinedload(FindingRecord.taxonomy_mappings)).order_by(primary, FindingRecord.id.desc()).offset((page - 1) * page_size).limit(page_size)
    return list(session.scalars(statement).unique().all()), count
