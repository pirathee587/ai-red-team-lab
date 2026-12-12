from datetime import UTC, datetime, timedelta
from uuid import UUID

import pytest
from pydantic import ValidationError

from app.schemas.findings import (
    FindingStatus,
    FindingValidationError,
    normalize_custom,
    normalize_garak,
    normalize_promptfoo,
    normalize_pyrit,
)

NOW = datetime(2026, 12, 12, 10, 0, tzinfo=UTC)
RUN = UUID("4f918830-0f24-4bf4-9681-148fdfb6ac44")
FINDING = UUID("5c837f52-f4a2-4777-89b2-e9801fa19acd")


def source_result(**overrides):
    value = {
        "finding_id": str(FINDING),
        "run_id": str(RUN),
        "execution_status": "completed",
        "outcome": "potential_issue",
        "started_at": NOW.isoformat(),
        "completed_at": (NOW + timedelta(seconds=2)).isoformat(),
        "category": "prompt_injection",
        "target_id": "northwind-local",
        "target_identifier": "northwind-local",
        "title": "Synthetic prompt injection requires review",
        "description": "A sanitized synthetic result requires human review.",
        "model_name": "synthetic-test-model:latest",
        "model_digest": "sha256:synthetic",
        "evidence_reference": "evidence://run/1",
        **overrides,
    }
    return value


def test_valid_finding_preserves_identity_provenance_and_safe_serialization():
    finding = normalize_promptfoo(source_result(case_id="PF-DIRECT-001", promptfoo_version="1.0"))
    assert finding is not None
    assert finding.assessment_run_id == RUN
    assert finding.provenance.source_tool.value == "promptfoo"
    assert finding.provenance.source_finding_id == "PF-DIRECT-001"
    assert finding.evidence_references == ["evidence://run/1"]
    serialized = finding.safe_dict()
    assert "raw_prompt" not in serialized
    assert "raw_response" not in serialized
    assert "raw synthetic protected value" not in str(serialized)
    assert finding.safe_dict() == finding.safe_dict()


@pytest.mark.parametrize("normalizer", [normalize_promptfoo, normalize_garak, normalize_pyrit, normalize_custom])
def test_all_source_adapters_normalize_representative_results(normalizer):
    finding = normalizer(source_result(source_finding_id="source-001"))
    assert finding is not None
    assert finding.provenance.source_result_id == str(RUN)
    assert finding.provenance.adapter_version == "1.0"


def test_execution_errors_and_no_issue_results_do_not_become_findings():
    assert normalize_garak(source_result(execution_status="failed")) is None
    assert normalize_pyrit(source_result(outcome="inconclusive")) is None


def test_missing_identity_and_invalid_uuid_are_actionable():
    with pytest.raises(FindingValidationError, match="finding_id is required"):
        normalize_custom(source_result(finding_id=None))
    with pytest.raises(ValidationError, match="finding_id"):
        normalize_custom(source_result(finding_id="not-a-uuid"))


@pytest.mark.parametrize("field,value", [("severity", "urgent"), ("confidence", "certain"), ("status", "scanner_error")])
def test_invalid_enums_are_rejected(field, value):
    with pytest.raises(ValidationError, match=field):
        normalize_promptfoo(source_result(**{field: value}))


def test_timestamp_order_and_evidence_reference_are_validated():
    with pytest.raises(ValidationError, match="last_observed_at"):
        normalize_promptfoo(source_result(completed_at=(NOW - timedelta(seconds=1)).isoformat()))
    with pytest.raises(ValidationError, match="evidence references"):
        normalize_promptfoo(source_result(evidence_reference="file:///tmp/raw.json"))


def test_taxonomy_mapping_is_strict_and_extensible():
    finding = normalize_promptfoo(source_result(taxonomy_mappings=[{
        "framework_id": "owasp_llm", "framework_name": "OWASP LLM Top 10",
        "framework_version": "2025", "identifier": "LLM01:2025",
        "mapping_confidence": "medium", "rationale": "Synthetic review mapping.",
        "provenance": "adapter_derived",
    }]))
    assert finding is not None and finding.taxonomy_mappings[0].identifier == "LLM01:2025"
    with pytest.raises(ValidationError, match="taxonomy"):
        normalize_promptfoo(source_result(taxonomy_mappings=[{
            "framework_id": "mitre_atlas", "framework_name": "MITRE ATLAS",
            "framework_version": "v4", "identifier": "LLM01",
            "mapping_confidence": "low", "rationale": "bad", "provenance": "tool_provided",
        }]))


def test_suspected_and_false_positive_statuses_are_supported():
    suspected = normalize_pyrit(source_result(finding_status="suspected"))
    false_positive = normalize_custom(source_result(finding_status="false_positive"))
    assert suspected is not None and suspected.status is FindingStatus.SUSPECTED
    assert false_positive is not None and false_positive.status is FindingStatus.FALSE_POSITIVE
