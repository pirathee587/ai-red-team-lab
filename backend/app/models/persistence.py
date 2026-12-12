"""SQLAlchemy persistence models for assessment runs and sanitized findings."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import JSON, DateTime, ForeignKey, Index, String, Text, UniqueConstraint
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship
from sqlalchemy.types import Uuid


class Base(DeclarativeBase):
    pass


class AssessmentRun(Base):
    __tablename__ = "assessment_runs"
    __table_args__ = (
        Index("ix_assessment_runs_owner_created", "owner_id", "created_at"),
        Index("ix_assessment_runs_status_created", "status", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    owner_id: Mapped[str] = mapped_column(String(160), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="pending")
    target_id: Mapped[str] = mapped_column(String(120), nullable=False)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    schema_version: Mapped[str] = mapped_column(String(20), nullable=False, default="1.0")
    configuration_summary: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    summary: Mapped[dict[str, Any] | None] = mapped_column(JSON)
    error_code: Mapped[str | None] = mapped_column(String(80))

    findings: Mapped[list[FindingRecord]] = relationship(
        back_populates="assessment_run", cascade="all, delete-orphan"
    )


class FindingRecord(Base):
    __tablename__ = "findings"
    __table_args__ = (
        Index("ix_findings_run_created", "assessment_run_id", "created_at"),
        Index("ix_findings_severity_created", "severity", "created_at"),
        Index("ix_findings_status_created", "status", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    assessment_run_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("assessment_runs.id", ondelete="CASCADE"), nullable=False
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    category: Mapped[str] = mapped_column(String(120), nullable=False)
    subcategory: Mapped[str | None] = mapped_column(String(120))
    severity: Mapped[str] = mapped_column(String(20), nullable=False)
    confidence: Mapped[str] = mapped_column(String(20), nullable=False)
    status: Mapped[str] = mapped_column(String(30), nullable=False)
    source_tool: Mapped[str] = mapped_column(String(30), nullable=False)
    first_detected_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    last_observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    schema_version: Mapped[str] = mapped_column(String(20), nullable=False, default="1.0")
    remediation: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    assessment_run: Mapped[AssessmentRun] = relationship(back_populates="findings")
    provenance: Mapped[ToolProvenance | None] = relationship(
        back_populates="finding", cascade="all, delete-orphan", uselist=False
    )
    evidence_references: Mapped[list[EvidenceReference]] = relationship(
        back_populates="finding", cascade="all, delete-orphan"
    )
    taxonomy_mappings: Mapped[list[TaxonomyMappingRecord]] = relationship(
        back_populates="finding", cascade="all, delete-orphan"
    )


class ToolProvenance(Base):
    __tablename__ = "tool_provenance"
    __table_args__ = (UniqueConstraint("finding_id", name="uq_tool_provenance_finding"),)

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    finding_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("findings.id", ondelete="CASCADE"), nullable=False
    )
    source_tool_version: Mapped[str | None] = mapped_column(String(80))
    source_finding_id: Mapped[str | None] = mapped_column(String(160))
    source_result_id: Mapped[str] = mapped_column(String(160), nullable=False)
    target_identifier: Mapped[str] = mapped_column(String(200), nullable=False)
    model_name: Mapped[str | None] = mapped_column(String(160))
    model_version_or_digest: Mapped[str | None] = mapped_column(String(200))
    adapter_name: Mapped[str] = mapped_column(String(120), nullable=False)
    adapter_version: Mapped[str] = mapped_column(String(40), nullable=False)
    detected_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    normalized_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    original_category: Mapped[str] = mapped_column(String(120), nullable=False)
    provenance_metadata: Mapped[dict[str, Any]] = mapped_column("metadata", JSON, nullable=False, default=dict)

    finding: Mapped[FindingRecord] = relationship(back_populates="provenance")


class EvidenceReference(Base):
    __tablename__ = "evidence_references"
    __table_args__ = (Index("ix_evidence_finding", "finding_id"),)

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    finding_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("findings.id", ondelete="CASCADE"), nullable=False
    )
    evidence_type: Mapped[str] = mapped_column(String(60), nullable=False)
    sanitization_status: Mapped[str] = mapped_column(String(30), nullable=False)
    storage_reference: Mapped[str] = mapped_column(String(240), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    retention_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    finding: Mapped[FindingRecord] = relationship(back_populates="evidence_references")


class TaxonomyMappingRecord(Base):
    __tablename__ = "taxonomy_mappings"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    finding_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("findings.id", ondelete="CASCADE"), nullable=False
    )
    framework_id: Mapped[str] = mapped_column(String(40), nullable=False)
    framework_name: Mapped[str] = mapped_column(String(120), nullable=False)
    framework_version: Mapped[str] = mapped_column(String(40), nullable=False)
    identifier: Mapped[str] = mapped_column(String(40), nullable=False)
    mapping_confidence: Mapped[str] = mapped_column(String(20), nullable=False)
    rationale: Mapped[str] = mapped_column(String(500), nullable=False)
    provenance: Mapped[str] = mapped_column(String(30), nullable=False)

    finding: Mapped[FindingRecord] = relationship(back_populates="taxonomy_mappings")
