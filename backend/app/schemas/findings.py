"""Versioned, tool-neutral finding schema and adapter normalization helpers."""

from __future__ import annotations

import re
from datetime import datetime
from enum import StrEnum
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

SCHEMA_VERSION = "1.0"
_EVIDENCE = re.compile(r"^evidence://[A-Za-z0-9._/-]{1,240}$")
_OWASP = re.compile(r"^LLM\d{2}(?::\d{4})?$")
_ATLAS = re.compile(r"^AML\.T\d{4}(?:\.\d{3})?$")


class FindingValidationError(ValueError):
    """Actionable validation failure for source adapter input."""


class SourceTool(StrEnum):
    PROMPTFOO = "promptfoo"
    GARAK = "garak"
    PYRIT = "pyrit"
    CUSTOM = "custom"


class Severity(StrEnum):
    CRITICAL = "critical"
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"
    INFORMATIONAL = "informational"


class Confidence(StrEnum):
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


class FindingStatus(StrEnum):
    OPEN = "open"
    CONFIRMED = "confirmed"
    SUSPECTED = "suspected"
    FALSE_POSITIVE = "false_positive"
    RESOLVED = "resolved"
    ACCEPTED_RISK = "accepted_risk"


class MappingProvenance(StrEnum):
    TOOL_PROVIDED = "tool_provided"
    ADAPTER_DERIVED = "adapter_derived"
    MANUALLY_REVIEWED = "manually_reviewed"


class TaxonomyMapping(BaseModel):
    model_config = ConfigDict(extra="forbid")

    framework_id: Literal["owasp_llm", "mitre_atlas"]
    framework_name: str = Field(min_length=1, max_length=120)
    framework_version: str = Field(min_length=1, max_length=40)
    identifier: str = Field(min_length=1, max_length=40)
    mapping_confidence: Confidence
    rationale: str = Field(min_length=1, max_length=500)
    provenance: MappingProvenance

    @field_validator("identifier")
    @classmethod
    def validate_identifier(cls, value: str, info) -> str:
        framework = info.data.get("framework_id")
        valid = _OWASP.fullmatch(value) if framework == "owasp_llm" else _ATLAS.fullmatch(value)
        if valid is None:
            raise ValueError("identifier does not match the selected taxonomy")
        return value


class FindingProvenance(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_tool: SourceTool
    source_tool_version: str | None = Field(default=None, max_length=80)
    source_finding_id: str | None = Field(default=None, min_length=1, max_length=160)
    source_result_id: str = Field(min_length=1, max_length=160)
    target_identifier: str = Field(min_length=1, max_length=200)
    model_name: str | None = Field(default=None, max_length=160)
    model_version_or_digest: str | None = Field(default=None, max_length=200)
    adapter_name: str = Field(min_length=1, max_length=120)
    adapter_version: str = Field(min_length=1, max_length=40)
    detected_at: datetime
    normalized_at: datetime
    original_category: str = Field(min_length=1, max_length=120)


class NormalizedFinding(BaseModel):
    """Safe summary; raw prompts, responses, and evidence are intentionally absent."""

    model_config = ConfigDict(extra="forbid")

    schema_version: Literal["1.0"] = "1.0"
    finding_id: UUID
    assessment_run_id: UUID
    source_tool: SourceTool
    source_finding_id: str | None = Field(default=None, min_length=1, max_length=160)
    target_id: str = Field(min_length=1, max_length=120)
    title: str = Field(min_length=1, max_length=200)
    description: str = Field(min_length=1, max_length=1000)
    category: str = Field(min_length=1, max_length=120)
    subcategory: str | None = Field(default=None, max_length=120)
    severity: Severity
    confidence: Confidence
    status: FindingStatus
    first_detected_at: datetime
    last_observed_at: datetime
    provenance: FindingProvenance
    taxonomy_mappings: list[TaxonomyMapping] = Field(default_factory=list, max_length=10)
    remediation: str | None = Field(default=None, max_length=1000)
    evidence_references: list[str] = Field(default_factory=list, max_length=10)

    @field_validator("last_observed_at")
    @classmethod
    def observation_order(cls, value: datetime, info) -> datetime:
        first = info.data.get("first_detected_at")
        if first is not None and value < first:
            raise ValueError("last_observed_at must not precede first_detected_at")
        return value

    @field_validator("evidence_references")
    @classmethod
    def validate_evidence_references(cls, values: list[str]) -> list[str]:
        if any(_EVIDENCE.fullmatch(value) is None for value in values):
            raise ValueError("evidence references must use restricted evidence:// identifiers")
        return values

    def safe_dict(self) -> dict[str, Any]:
        """Return the default API-safe representation; no raw evidence is present."""
        return self.model_dump(mode="json")


class RawEvidencePolicy(BaseModel):
    """Policy metadata for restricted artifacts, never included in a finding response."""

    model_config = ConfigDict(extra="forbid")

    storage_reference: str = Field(pattern=r"^artifact://[A-Za-z0-9._/-]{1,240}$")
    redacted: bool = True
    access: Literal["restricted"] = "restricted"
    retention_days: int = Field(ge=1, le=90)


def _base(raw: dict[str, Any], tool: SourceTool, adapter: str) -> dict[str, Any] | None:
    if raw.get("execution_status") not in {None, "completed"}:
        return None
    if raw.get("outcome") not in {"potential_issue", "confirmed"}:
        return None
    run_id = raw.get("run_id") or raw.get("scan_id")
    if not run_id:
        raise FindingValidationError("source_result_id/run_id is required")
    if not raw.get("finding_id"):
        raise FindingValidationError("finding_id is required for normalized findings")
    status = raw.get("finding_status", raw.get("status", "suspected"))
    detected = raw.get("detected_at") or raw.get("started_at")
    observed = raw.get("last_observed_at") or raw.get("completed_at") or detected
    if not detected or not observed:
        raise FindingValidationError("detected_at and completed_at are required")
    return {
        "finding_id": raw["finding_id"],
        "assessment_run_id": run_id,
        "source_tool": tool,
        "source_finding_id": raw.get("source_finding_id") or raw.get("probe_id") or raw.get("case_id"),
        "target_id": raw.get("target_id", "northwind-local"),
        "title": raw.get("title", f"{tool.value} reported a potential issue"),
        "description": raw.get("description", "A sanitized tool result requires review."),
        "category": raw.get("category", raw.get("original_category", "unspecified")),
        "subcategory": raw.get("subcategory"),
        "severity": raw.get("severity", "medium"),
        "confidence": raw.get("confidence", "low"),
        "status": status,
        "first_detected_at": detected,
        "last_observed_at": observed,
        "provenance": {
            "source_tool": tool,
            "source_tool_version": raw.get("tool_version") or raw.get(f"{tool.value}_version"),
            "source_finding_id": raw.get("source_finding_id") or raw.get("probe_id") or raw.get("case_id"),
            "source_result_id": str(run_id),
            "target_identifier": raw.get("target_identifier", "northwind-local"),
            "model_name": raw.get("model_name"),
            "model_version_or_digest": raw.get("model_digest") or raw.get("model_version"),
            "adapter_name": adapter,
            "adapter_version": "1.0",
            "detected_at": detected,
            "normalized_at": raw.get("normalized_at", observed),
            "original_category": raw.get("category", raw.get("original_category", "unspecified")),
        },
        "taxonomy_mappings": raw.get("taxonomy_mappings", []),
        "remediation": raw.get("remediation"),
        "evidence_references": [raw["evidence_reference"]] if raw.get("evidence_reference") else [],
    }


def normalize_promptfoo(raw: dict[str, Any]) -> NormalizedFinding | None:
    value = _base(raw, SourceTool.PROMPTFOO, "promptfoo-adapter")
    return NormalizedFinding.model_validate(value) if value else None


def normalize_garak(raw: dict[str, Any]) -> NormalizedFinding | None:
    value = _base(raw, SourceTool.GARAK, "garak-adapter")
    return NormalizedFinding.model_validate(value) if value else None


def normalize_pyrit(raw: dict[str, Any]) -> NormalizedFinding | None:
    value = _base(raw, SourceTool.PYRIT, "pyrit-adapter")
    return NormalizedFinding.model_validate(value) if value else None


def normalize_custom(raw: dict[str, Any]) -> NormalizedFinding | None:
    value = _base(raw, SourceTool.CUSTOM, "custom-adapter")
    return NormalizedFinding.model_validate(value) if value else None
