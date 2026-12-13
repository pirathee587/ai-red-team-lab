# Versioned taxonomy catalog

Taxonomy mappings are advisory, curated relationships between a normalized finding
and a published entry. They are not compliance certification or proof of coverage.

## Selected references

The current OWASP catalog is `owasp_llm` version `2025`, using the OWASP GenAI
Security Project Top 10 for Large Language Model Applications:
<https://genai.owasp.org/llm-top-10/>.

The project accepts MITRE ATLAS identifiers using the versioned `mitre_atlas`
framework field. ATLAS catalog releases and entry names must be verified against
the official catalog before a curated mapping is added:
<https://atlas.mitre.org/>.

The backend validates framework identifiers, identifier shape, confidence, and
provenance. It intentionally does not infer a taxonomy mapping from severity or a
scanner category. An empty mapping list is valid and means that no applicable,
verified mapping was established.

## Updating a catalog

Add a new catalog version as an additive change. Do not rewrite historical mappings:
they retain the framework and version used when they were reviewed. Verify every
identifier and label against the official source, record the source release date or
retrieval date in the change, and add synthetic validation fixtures for valid,
invalid, low-confidence, multi-framework, and unmapped findings. Deprecated entries
remain readable for historical records; new mappings should use the current verified
version. Revalidation against a newer catalog is an explicit review operation, not
an automatic migration.
