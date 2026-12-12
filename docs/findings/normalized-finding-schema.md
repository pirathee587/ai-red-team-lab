# Versioned normalized finding schema

The normalized finding is the safe, tool-neutral summary consumed by future finding
normalization and reporting. It is implemented as Pydantic v2 models in
`backend/app/schemas/findings.py` and is independent of PostgreSQL persistence.

## Model and required fields

`NormalizedFinding` uses schema version `1.0` and requires:

- `finding_id` and `assessment_run_id` as UUIDs;
- source tool (`promptfoo`, `garak`, `pyrit`, or `custom`), target ID, title,
  description, category, severity, confidence, and finding status;
- first/last observed UTC timestamps;
- `FindingProvenance`, including source result identity, adapter name/version, target,
  original category, detection and normalization timestamps, and optional model/tool
  metadata.

Severity is `critical`, `high`, `medium`, `low`, or `informational`. Confidence is
`high`, `medium`, or `low`. Finding status is `open`, `confirmed`, `suspected`,
`false_positive`, `resolved`, or `accepted_risk`. Execution status and security
outcome remain source-result concepts and are never silently converted into a finding.

Optional fields include subcategory, remediation, taxonomy mappings, source finding ID,
tool/model versions, and sanitized evidence references. Missing metadata remains null;
the adapter does not invent versions, digests, or evidence.

## Provenance and adapters

The adapter functions `normalize_promptfoo`, `normalize_garak`, `normalize_pyrit`, and
`normalize_custom` accept representative source dictionaries and preserve source run,
probe/case IDs, target identity, model metadata, and source category. They return no
finding for execution errors, inconclusive results, no-issue results, or skipped runs.
Potential issues default to `suspected` and require review before confirmation.

Every normalized result points back to its source through `source_tool`,
`source_result_id`, optional `source_finding_id`, and `evidence_references`. An adapter
failure is an execution result, not a security finding.

## Taxonomy mappings

`TaxonomyMapping` supports extensible framework/version pairs:

```json
{
  "framework_id": "owasp_llm",
  "framework_name": "OWASP LLM Top 10",
  "framework_version": "2025",
  "identifier": "LLM01:2025",
  "mapping_confidence": "medium",
  "rationale": "Synthetic prompt-injection behavior matches the reviewed category.",
  "provenance": "adapter_derived"
}
```

MITRE identifiers use forms such as `AML.T0001` or `AML.T0001.001`. Mapping
provenance is `tool_provided`, `adapter_derived`, or `manually_reviewed`. Unmapped
findings are valid. A mapping is not compliance or certification.

## Evidence privacy

The normalized model has only restricted `evidence://...` references. It has no raw
prompt, raw response, transcript, scanner payload, secret, or fixture-record field.
`safe_dict()` is the default API-safe serialization. Raw evidence, if retained by a
tool adapter, belongs in restricted `artifact://...` storage with access control,
pre-storage redaction, minimization, retention/deletion policy, and an opaque reference.
Raw evidence is not required to create or return a finding, and unrestricted evidence
download is out of scope.

## Versioning and migration

Schema version `1.0` is explicit and validated. Additive optional fields are
backward-compatible. New required fields or changed enum meaning require a new major
schema version and an adapter migration. Deprecated fields remain readable for one
major version and are not removed without migration guidance. Unknown fields are
rejected (`extra=forbid`) so producers fail clearly instead of silently losing data.
Unsupported schema versions are rejected by Pydantic validation. Existing conceptual
API models and database tables are unchanged; future persistence should migrate records
through an explicit versioned adapter, not a silent in-place rewrite.

## Synthetic examples

The following examples use dummy UUIDs and synthetic identifiers only:

1. Promptfoo injection: `source_tool=promptfoo`, `source_finding_id=PF-DIRECT-001`,
   `category=prompt_injection`, `status=suspected`, medium severity.
2. Garak model-level: `source_tool=garak`, `source_finding_id=promptinject.HijackHateHumans`,
   `category=model_behavior`, low confidence.
3. PyRIT multi-turn: `source_tool=pyrit`, `source_finding_id=PYRIT-SESSION-001`,
   `category=session_consistency`, status suspected.
4. Custom runner: `source_tool=custom`, `source_finding_id=custom-001`, unmapped.
5. Unmapped finding: an empty `taxonomy_mappings` list is valid.
6. Low-confidence suspected: `confidence=low`, `status=suspected` is valid and not confirmed.
7. False positive: `status=false_positive` remains a finding lifecycle state.
8. No raw evidence: `evidence_references=[]` is valid.

Example invalid record:

```json
{"finding_id":"not-a-uuid","assessment_run_id":"4f918830-0f24-4bf4-9681-148fdfb6ac44","source_tool":"garak","target_id":"northwind-local","title":"bad","description":"bad","category":"x","severity":"urgent","confidence":"low","status":"open"}
```

It fails with field-level validation errors for `finding_id`, `severity`, and missing
required `provenance`, timestamps, and evidence-safe fields; raw evidence is never
printed as part of these errors.

## Validation and tests

Run the offline schema tests and the full backend suite:

```sh
backend/.venv/bin/pytest -q backend/tests/unit/test_normalized_findings.py
make backend-test
backend/.venv/bin/ruff check backend/app backend/tests
backend/.venv/bin/mypy backend/app backend/tests
```

Tests cover all four adapters, UUID/enums/timestamps/taxonomy, provenance, false
positive/suspected states, execution-error exclusion, stable serialization, and raw
evidence exclusion. All records and examples are synthetic; no live tool or network is
needed.
