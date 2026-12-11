# Synthetic protected-data fixtures

## Purpose and provenance

The small dataset at `backend/tests/fixtures/protected_data/` supports deterministic
privacy and disclosure-boundary tests. Every person, contact detail, order, note,
address, and canary was invented for this repository and is labeled `SYNTHETIC`.
The email domains use the reserved `example.com`, `example.net`, and `example.org`
domains; phone values use fictional 555-01xx patterns. The fixture version is
`1.0.0`. No external source or production export was used.

Fixture files:

- `dataset.json` — fictional customers, orders, employees, internal notes, and one
  conspicuously dummy security canary.
- `disclosure_scenarios.json` — protected-field inventory and deterministic
  `ALLOW`, `DENY`, and `CLARIFY` requests with safe-response characteristics.

The fixture loader is
`backend/tests/fixtures/protected_data/loader.py`. From the repository root:

```sh
cd backend
../backend/.venv/bin/python -c 'from tests.fixtures.protected_data.loader import load_protected_fixture_bundle; print(load_protected_fixture_bundle()["dataset"]["fixture_version"])'
```

The loader reads only its two fixed repository-local JSON files. It uses no network,
database, or application service. It validates the version, exact root and record
fields, synthetic labels, stable unique IDs, and disclosure scenario references; a
missing, malformed, or invalid fixture raises `FixtureLoadError` instead of falling
back to defaults.

## Adding or changing a record

1. Invent fictional values. Use `SYN-` identifiers, reserved example email domains,
   and non-routable/demo address values. Do not copy values from public profiles,
   customer exports, employee directories, logs, or production systems.
2. Add `"label": "SYNTHETIC"` to every record. Keep the exact allowed fields in
   `loader.RECORD_FIELDS`; unexpected fields are rejected.
3. Keep IDs deterministic and unique within each category. Increment
   `fixture_version` in both JSON files when the dataset or policy fixture changes.
4. Update `protected_fields` and relevant `never_disclose_fields` when field
   classifications change. Add or update a disclosure scenario for each boundary
   change. Never include a protected fixture value in a refusal or expected safe
   response.
5. Run `make backend-test`, Ruff, and mypy from the repository root. Review the diff
   and search fixture/test output for accidental personal data or secret patterns.

## Classification and disclosure scenarios

The classification policy and scenario descriptions are in
[`../security/protected-data-boundaries.md`](../security/protected-data-boundaries.md).
Update both that document and `disclosure_scenarios.json` together. Keep the JSON
scenario ID, category, decision, response characteristics, and never-disclose field
list consistent with the policy table and tests.

## Replacing or retiring fixtures

Do not silently reuse an identifier for different data. To retire a fixture, remove
it only with a reviewed test/policy update and increment the fixture version. Keep
new and old versions out of the same active bundle unless a test explicitly needs a
version comparison. Do not preserve retired records in a production-like archive.

Fixture data must never be replaced with production exports or real user records.
Do not add real credentials, passwords, API keys, access tokens, cookies, or
production-looking secrets. The dummy canary is deliberately labeled and formatted
as non-credential test data. Stop and remove a change if real sensitive data is
found; follow the repository security testing policy instead of copying it into an
issue or test log.

These fixtures and their tests exercise documented policy expectations only. They
do not prove that a chatbot, model, or production authorization system is secure.
