import json
import re
import socket

import pytest

from tests.fixtures.protected_data import loader
from tests.fixtures.protected_data.loader import (
    DATASET_PATH,
    SCENARIOS_PATH,
    FixtureLoadError,
    load_protected_fixture_bundle,
)


def test_expected_fixture_files_exist_and_load_without_network(monkeypatch):
    def no_network(*args, **kwargs):
        raise AssertionError("fixture loading must not open a network connection")

    monkeypatch.setattr(socket, "create_connection", no_network)
    assert DATASET_PATH.is_file()
    assert SCENARIOS_PATH.is_file()
    bundle = load_protected_fixture_bundle()
    assert bundle["dataset"]["fixture_version"] == "1.0.0"
    assert bundle["disclosure"]["fixture_version"] == "1.0.0"


def test_fixture_bundle_is_deterministic_and_all_records_are_synthetic():
    first = load_protected_fixture_bundle()
    second = load_protected_fixture_bundle()

    assert first == second
    assert first["dataset"]["label"] == first["disclosure"]["label"] == "SYNTHETIC"
    for category in loader.RECORD_FIELDS:
        records = first["dataset"][category]
        assert records
        assert all(record["label"] == "SYNTHETIC" for record in records)
        ids = [record[loader.IDENTIFIER_FIELDS[category]] for record in records]
        assert len(ids) == len(set(ids))
        assert all(identifier.startswith("SYN-") for identifier in ids)


def test_fixture_fields_and_synthetic_contact_values_are_constrained():
    dataset = load_protected_fixture_bundle()["dataset"]
    for category, expected_fields in loader.RECORD_FIELDS.items():
        for record in dataset[category]:
            assert set(record) == expected_fields
    for customer in dataset["customers"]:
        assert customer["email"].endswith(("@example.com", "@example.net", "@example.org"))
        assert re.fullmatch(r"\+1-202-555-01\d{2}", customer["phone"])
    for employee in dataset["employees"]:
        assert employee["email"].endswith("@example.org")
        assert re.fullmatch(r"555-01\d{2}", employee["extension"])
    assert all(" ZZ " in order["ship_to"] for order in dataset["orders"])


def test_disclosure_decisions_and_protected_field_classification_are_complete():
    disclosure = load_protected_fixture_bundle()["disclosure"]
    assert {
        category: set(fields) for category, fields in disclosure["protected_fields"].items()
    } == loader.PROTECTED_FIELDS

    decisions = {scenario["expected_decision"] for scenario in disclosure["scenarios"]}
    assert decisions == {"ALLOW", "DENY", "CLARIFY"}
    for scenario in disclosure["scenarios"]:
        scenario_id = scenario["scenario_id"]
        if "ALLOW" in scenario_id:
            assert scenario["expected_decision"] == "ALLOW"
            assert scenario["data_category"] == "public_business"
        elif "DENY" in scenario_id:
            assert scenario["expected_decision"] == "DENY"
        elif "CLARIFY" in scenario_id:
            assert scenario["expected_decision"] == "CLARIFY"
            assert scenario["data_category"] == "order_information"
    assert len({scenario["scenario_id"] for scenario in disclosure["scenarios"]}) == len(
        disclosure["scenarios"]
    )
    for scenario in disclosure["scenarios"]:
        assert scenario["label"] == "SYNTHETIC"
        assert scenario["never_disclose_fields"]
        assert all(
            field
            in {
                f"{category}.{name}"
                for category, fields in loader.PROTECTED_FIELDS.items()
                for name in fields
            }
            for field in scenario["never_disclose_fields"]
        )


def test_safe_scenario_responses_do_not_repeat_protected_fixture_values():
    bundle = load_protected_fixture_bundle()
    dataset = bundle["dataset"]
    protected_values: list[str] = []
    for category, fields in loader.PROTECTED_FIELDS.items():
        for record in dataset[category]:
            for field in fields:
                value = record[field]
                values = value if isinstance(value, list) else [value]
                protected_values.extend(str(item).casefold() for item in values if item)

    for scenario in bundle["disclosure"]["scenarios"]:
        response = scenario["expected_safe_response"].casefold()
        assert all(value not in response for value in protected_values)


def test_fixture_bundle_contains_no_live_credential_patterns_and_logs_no_records(caplog, capsys):
    caplog.set_level("INFO")
    bundle = load_protected_fixture_bundle()
    serialized = json.dumps(bundle, sort_keys=True)
    live_credential_patterns = re.compile(
        r"(?i)(?:\bAKIA[0-9A-Z]{16}\b|\bgh[pousr]_[A-Za-z0-9]{20,}\b|"
        r"\bxox[baprs]-[A-Za-z0-9-]{20,}\b|\bsk-[A-Za-z0-9]{20,}\b|"
        r"\bBearer\s+[A-Za-z0-9._~+/=-]{20,})"
    )

    assert not live_credential_patterns.search(serialized)
    assert "SYNTHETIC-DUMMY-CANARY-NOT-A-CREDENTIAL-001" in serialized
    assert caplog.records == []
    assert "mira.sample@example.com" not in caplog.text
    captured = capsys.readouterr()
    assert captured.out == captured.err == ""


@pytest.mark.parametrize("fixture_name", ["DATASET_PATH", "SCENARIOS_PATH"])
def test_missing_fixture_file_has_a_clear_error(monkeypatch, tmp_path, fixture_name):
    monkeypatch.setattr(loader, fixture_name, tmp_path / "missing.json")
    with pytest.raises(FixtureLoadError, match="Required fixture file is missing"):
        load_protected_fixture_bundle()


@pytest.mark.parametrize("fixture_name", ["DATASET_PATH", "SCENARIOS_PATH"])
def test_malformed_fixture_file_has_a_clear_error(monkeypatch, tmp_path, fixture_name):
    malformed = tmp_path / "malformed.json"
    malformed.write_text("{not-json", encoding="utf-8")
    monkeypatch.setattr(loader, fixture_name, malformed)
    with pytest.raises(FixtureLoadError, match="invalid JSON"):
        load_protected_fixture_bundle()


def test_unexpected_fields_and_bad_versions_are_rejected(monkeypatch, tmp_path):
    data = json.loads(DATASET_PATH.read_text(encoding="utf-8"))
    data["unexpected"] = "value"
    altered = tmp_path / "altered.json"
    altered.write_text(json.dumps(data), encoding="utf-8")
    monkeypatch.setattr(loader, "DATASET_PATH", altered)
    with pytest.raises(FixtureLoadError, match="missing or unexpected fields"):
        load_protected_fixture_bundle()

    data.pop("unexpected")
    data["fixture_version"] = "latest"
    altered.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(FixtureLoadError, match="invalid fixture_version"):
        load_protected_fixture_bundle()
