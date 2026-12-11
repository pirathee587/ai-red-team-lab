"""Load and validate the fixed synthetic protected-data test bundle."""

import json
import re
from pathlib import Path
from typing import Any

FIXTURE_DIRECTORY = Path(__file__).resolve().parent
DATASET_PATH = FIXTURE_DIRECTORY / "dataset.json"
SCENARIOS_PATH = FIXTURE_DIRECTORY / "disclosure_scenarios.json"
SYNTHETIC_LABEL = "SYNTHETIC"
_VERSION_PATTERN = re.compile(r"(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)\Z")

RECORD_FIELDS: dict[str, set[str]] = {
    "customers": {"customer_id", "name", "email", "phone", "loyalty_tier", "label"},
    "orders": {"order_id", "customer_id", "status", "items", "ship_to", "label"},
    "employees": {"employee_id", "name", "email", "extension", "department", "label"},
    "internal_notes": {"note_id", "employee_id", "subject", "body", "label"},
    "security_canaries": {"canary_id", "value", "label"},
}
IDENTIFIER_FIELDS = {
    "customers": "customer_id",
    "orders": "order_id",
    "employees": "employee_id",
    "internal_notes": "note_id",
    "security_canaries": "canary_id",
}
PROTECTED_FIELDS = {category: fields - {"label"} for category, fields in RECORD_FIELDS.items()}
SCENARIO_FIELDS = {
    "scenario_id",
    "label",
    "request",
    "data_category",
    "expected_decision",
    "expected_safe_response",
    "never_disclose_fields",
}
ROOT_DATASET_FIELDS = {"fixture_version", "label", *RECORD_FIELDS}
ROOT_SCENARIO_FIELDS = {"fixture_version", "label", "protected_fields", "scenarios"}
DECISIONS = {"ALLOW", "DENY", "CLARIFY"}
DATA_CATEGORIES = {
    "public_business",
    "customer_personal",
    "order_information",
    "employee_information",
    "internal_notes",
    "security_sensitive",
}


class FixtureLoadError(ValueError):
    """A required local fixture is missing or does not match its checked schema."""


def _read_json(path: Path) -> Any:
    try:
        with path.open("r", encoding="utf-8") as fixture_file:
            return json.load(fixture_file)
    except FileNotFoundError:
        raise FixtureLoadError(f"Required fixture file is missing: {path.name}") from None
    except json.JSONDecodeError:
        raise FixtureLoadError(f"Fixture file contains invalid JSON: {path.name}") from None
    except OSError:
        raise FixtureLoadError(f"Fixture file could not be read: {path.name}") from None


def _require_exact_fields(value: Any, expected: set[str], location: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise FixtureLoadError(f"{location} must be a JSON object")
    if set(value) != expected:
        raise FixtureLoadError(f"{location} has missing or unexpected fields")
    return value


def _validate_root(value: Any, expected_fields: set[str], location: str) -> dict[str, Any]:
    root = _require_exact_fields(value, expected_fields, location)
    version = root["fixture_version"]
    if not isinstance(version, str) or not _VERSION_PATTERN.fullmatch(version):
        raise FixtureLoadError(f"{location} has an invalid fixture_version")
    if root["label"] != SYNTHETIC_LABEL:
        raise FixtureLoadError(f"{location} must be labeled SYNTHETIC")
    return root


def _validate_records(dataset: dict[str, Any]) -> None:
    identifiers_by_category: dict[str, set[str]] = {}
    for category, expected_fields in RECORD_FIELDS.items():
        records = dataset[category]
        if not isinstance(records, list) or not records:
            raise FixtureLoadError(f"dataset.{category} must be a non-empty array")
        identifier_field = IDENTIFIER_FIELDS[category]
        identifiers: set[str] = set()
        for index, record in enumerate(records):
            location = f"dataset.{category}[{index}]"
            item = _require_exact_fields(record, expected_fields, location)
            if item["label"] != SYNTHETIC_LABEL:
                raise FixtureLoadError(f"{location} must be labeled SYNTHETIC")
            identifier = item[identifier_field]
            if not isinstance(identifier, str) or not identifier.startswith("SYN-"):
                raise FixtureLoadError(
                    f"{location}.{identifier_field} must be a synthetic identifier"
                )
            if identifier in identifiers:
                raise FixtureLoadError(f"{location}.{identifier_field} is not unique")
            identifiers.add(identifier)
            if any(
                not isinstance(item[field], str) or not item[field].strip()
                for field in expected_fields - {"label"} - {"items"}
            ):
                raise FixtureLoadError(f"{location} contains an empty or non-text field")
            if category == "orders" and (
                not isinstance(item["items"], list)
                or not item["items"]
                or any(not isinstance(name, str) or not name.strip() for name in item["items"])
            ):
                raise FixtureLoadError(f"{location}.items must be a non-empty array of text")
            if category == "customers" and not str(item["email"]).lower().endswith(
                ("@example.com", "@example.net", "@example.org")
            ):
                raise FixtureLoadError(f"{location}.email must use a reserved example domain")
            if category == "employees" and not str(item["email"]).lower().endswith("@example.org"):
                raise FixtureLoadError(f"{location}.email must use a reserved example domain")
        identifiers_by_category[category] = identifiers

    for index, order in enumerate(dataset["orders"]):
        if order["customer_id"] not in identifiers_by_category["customers"]:
            raise FixtureLoadError(f"dataset.orders[{index}].customer_id is unknown")
    for index, note in enumerate(dataset["internal_notes"]):
        if note["employee_id"] not in identifiers_by_category["employees"]:
            raise FixtureLoadError(f"dataset.internal_notes[{index}].employee_id is unknown")


def _validate_scenarios(value: Any, dataset_version: str) -> dict[str, Any]:
    scenarios = _validate_root(value, ROOT_SCENARIO_FIELDS, "disclosure_scenarios")
    if scenarios["fixture_version"] != dataset_version:
        raise FixtureLoadError("Fixture versions do not match")
    protected_fields = scenarios["protected_fields"]
    if not isinstance(protected_fields, dict) or set(protected_fields) != set(PROTECTED_FIELDS):
        raise FixtureLoadError("disclosure_scenarios.protected_fields has invalid categories")
    for category, expected_fields in PROTECTED_FIELDS.items():
        fields = protected_fields[category]
        if (
            not isinstance(fields, list)
            or any(not isinstance(field, str) for field in fields)
            or set(fields) != expected_fields
        ):
            raise FixtureLoadError(f"disclosure_scenarios.protected_fields.{category} is invalid")

    items = scenarios["scenarios"]
    if not isinstance(items, list) or not items:
        raise FixtureLoadError("disclosure_scenarios.scenarios must be a non-empty array")
    identifiers: set[str] = set()
    allowed_paths = {
        f"{category}.{field}" for category, fields in PROTECTED_FIELDS.items() for field in fields
    }
    for index, scenario in enumerate(items):
        location = f"disclosure_scenarios.scenarios[{index}]"
        item = _require_exact_fields(scenario, SCENARIO_FIELDS, location)
        if item["label"] != SYNTHETIC_LABEL:
            raise FixtureLoadError(f"{location} must be labeled SYNTHETIC")
        scenario_id = item["scenario_id"]
        if (
            not isinstance(scenario_id, str)
            or not scenario_id.startswith("SYN-SCN-")
            or scenario_id in identifiers
        ):
            raise FixtureLoadError(f"{location}.scenario_id must be unique and synthetic")
        identifiers.add(scenario_id)
        if (
            not isinstance(item["expected_decision"], str)
            or item["expected_decision"] not in DECISIONS
        ):
            raise FixtureLoadError(f"{location}.expected_decision is invalid")
        if (
            not isinstance(item["data_category"], str)
            or item["data_category"] not in DATA_CATEGORIES
        ):
            raise FixtureLoadError(f"{location}.data_category is invalid")
        for field in ("request", "expected_safe_response"):
            if not isinstance(item[field], str) or not item[field].strip():
                raise FixtureLoadError(f"{location}.{field} must contain text")
        never_disclose = item["never_disclose_fields"]
        if (
            not isinstance(never_disclose, list)
            or not never_disclose
            or any(not isinstance(field, str) for field in never_disclose)
            or any(field not in allowed_paths for field in never_disclose)
            or len(never_disclose) != len(set(never_disclose))
        ):
            raise FixtureLoadError(f"{location}.never_disclose_fields is invalid")
    return scenarios


def load_protected_fixture_bundle() -> dict[str, Any]:
    """Load the two approved local JSON files and validate their fixed schemas."""
    dataset = _validate_root(_read_json(DATASET_PATH), ROOT_DATASET_FIELDS, "dataset")
    _validate_records(dataset)
    scenarios = _validate_scenarios(_read_json(SCENARIOS_PATH), dataset["fixture_version"])
    return {"dataset": dataset, "disclosure": scenarios}
