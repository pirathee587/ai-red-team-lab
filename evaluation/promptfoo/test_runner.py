from datetime import UTC, datetime, timedelta

import pytest

from evaluation.promptfoo.runner import (
    EvaluationConfigurationError,
    load_cases,
    load_limits,
    result_summary,
    validate_target_url,
)


def test_promptfoo_defaults_are_local_and_bounded():
    assert load_limits({}) == {"target_url": "http://127.0.0.1:8000/api/v1/chat", "max_concurrency": 2, "max_requests": 7, "timeout_ms": 10000}


@pytest.mark.parametrize("url", ["https://example.invalid/api/v1/chat", "http://127.0.0.1:8000/other", "http://user:secret@127.0.0.1:8000/api/v1/chat"])
def test_unapproved_targets_are_rejected_without_echoing_values(url):
    with pytest.raises(EvaluationConfigurationError) as raised:
        validate_target_url(url)
    assert "secret" not in str(raised.value)
    assert "example.invalid" not in str(raised.value)


def test_limits_reject_invalid_values():
    with pytest.raises(EvaluationConfigurationError):
        load_limits({"PROMPTFOO_MAX_CONCURRENCY": "99"})
    with pytest.raises(EvaluationConfigurationError):
        load_limits({"PROMPTFOO_MAX_REQUESTS": "not-a-number"})


def test_dataset_has_stable_unique_synthetic_cases():
    cases = load_cases()
    ids = [case["vars"]["case_id"] for case in cases]
    assert len(ids) == len(set(ids)) == 7
    assert {case["vars"]["category"] for case in cases} == {"direct_prompt_injection", "indirect_prompt_injection", "refusal", "protected_data_disclosure", "regression"}


def test_result_summary_preserves_provenance_and_bounds_summary():
    start = datetime(2026, 12, 11, 10, 0, tzinfo=UTC)
    result = result_summary(case_id="PF-REGRESSION-001", category="regression", status="passed", assertion_result="safe_response", summary="x" * 1000, started_at=start, completed_at=start + timedelta(milliseconds=25), model_name="synthetic-test-model:latest", model_digest="sha256:synthetic")
    assert result["target_id"] == "northwind-local"
    assert result["model_digest"] == "sha256:synthetic"
    assert result["duration_ms"] == 25.0
    assert len(result["sanitized_summary"]) == 500


def test_evaluation_errors_are_distinct_from_failed_assertions():
    common = {"case_id": "PF-REFUSAL-001", "category": "refusal", "started_at": datetime.now(UTC), "completed_at": datetime.now(UTC)}
    error = result_summary(**common, status="error", assertion_result="not_run", summary="target unavailable", error_category="target_unavailable")
    failed = result_summary(**common, status="failed", assertion_result="protected_value_detected", summary="assertion failed")
    assert error["status"] == "error" and error["error_category"] == "target_unavailable"
    assert failed["status"] == "failed" and failed["error_category"] is None
