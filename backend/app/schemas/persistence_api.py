from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.findings import Confidence, FindingStatus, Severity, SourceTool


class ProvenanceResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    source_tool_version: str | None
    source_finding_id: str | None
    source_result_id: str
    target_identifier: str
    model_name: str | None
    model_version_or_digest: str | None
    adapter_name: str
    adapter_version: str
    detected_at: datetime
    normalized_at: datetime
    original_category: str


class TaxonomyMappingResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    framework_id: str
    framework_name: str
    framework_version: str
    identifier: str
    mapping_confidence: Confidence
    rationale: str
    provenance: str


class EvidenceReferenceResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    evidence_type: str
    sanitization_status: Literal["sanitized"]
    reference: str
    created_at: datetime
    retention_expires_at: datetime | None


class AssessmentRunResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    owner_id: str
    status: Literal["pending", "running", "completed", "failed", "cancelled"]
    target_id: str
    started_at: datetime | None
    completed_at: datetime | None
    created_at: datetime
    updated_at: datetime
    schema_version: str
    summary: dict[str, object] | None
    error_code: str | None


class FindingResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    assessment_run_id: UUID
    schema_version: str
    source_tool: SourceTool
    title: str
    description: str
    category: str
    subcategory: str | None
    severity: Severity
    confidence: Confidence
    status: FindingStatus
    first_detected_at: datetime
    last_observed_at: datetime
    created_at: datetime
    updated_at: datetime
    remediation: str | None
    provenance: ProvenanceResponse | None
    taxonomy_mappings: list[TaxonomyMappingResponse]
    evidence_references: list[EvidenceReferenceResponse]


class PageResponse[ItemT](BaseModel):
    items: list[ItemT]
    page: int = Field(ge=1)
    page_size: int = Field(ge=1, le=100)
    total: int = Field(ge=0)
