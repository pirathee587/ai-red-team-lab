# AI Red-Team Lab Threat Model

**Status:** Initial design assessment for the project foundation. This document describes risks and controls to build; it is not evidence that planned controls or tests have been implemented.

## A. Executive summary

The AI Red-Team Lab is a local development environment for assessing the Northwind Retail chatbot with synthetic customer and order records. Its security objectives are to keep tests inside an authorized boundary, prevent real data and credentials from entering prompts or artifacts, limit the effect of model and scanner failures, and preserve trustworthy test results.

Intended users are the project maintainer, developers, and testers explicitly authorized by the maintainer. The current repository is a foundation: a token-protected Ollama chat API exists, while the chatbot UI/application, scanner adapters, findings workflow, database tables, user/role authentication, request budgets, and production hardening are not implemented. The API and model endpoint must therefore be treated as development-only. The project is not approved for production data, production targets, autonomous external scanning, or certification claims.

## B. System overview

The intended request path is Angular Dashboard → FastAPI REST API → Northwind Retail Chatbot → Ollama. FastAPI is the only application component that accesses Supabase PostgreSQL. Angular receives only a public backend API URL and must never receive a database password or privileged Supabase key.

Promptfoo evaluates the chatbot over its HTTP API. PyRIT orchestrates controlled tests over that same API. Garak uses a documented adapter to the supported model interface. Those integrations are placeholders today; none is run by this foundation. PostgreSQL is managed by Supabase; the repository does not start a database container.

```mermaid
flowchart LR
  Tester["Authorized maintainer or tester"] --> UI["Angular dashboard"]
  UI --> API["FastAPI REST API"]
  API --> Bot["Northwind Retail chatbot<br/>planned"]
  Bot --> Ollama["Ollama model runtime<br/>local"]
  API --> DB[("Supabase PostgreSQL")]
  Promptfoo["Promptfoo<br/>planned"] -. bounded authorized HTTP tests .-> API
  PyRIT["PyRIT<br/>planned"] -. bounded authorized orchestration .-> API
  Garak["Garak adapter<br/>planned"] -. supported model interface .-> Ollama
```

Dashed links identify future test integrations, not active services. No test tool is permitted to select an arbitrary Internet target.

## C. Assets and security objectives

| Asset | Confidentiality objective | Integrity objective | Availability objective |
|---|---|---|---|
| Chatbot system prompts | Keep internal instructions out of user-visible answers and test artifacts. | Only maintainers may change the prompt; changes are reviewed and versioned. | Keep prompt size and inference cost bounded. |
| Model configuration and weights | Keep local model paths and configuration private where they reveal system details. | Pin and review model name, digest, source, and runtime settings when adopted. | Use a known local model and bounded inference settings. |
| Synthetic customer and order records | Use fictional values only; classify all fixtures as internal test data. | Keep fixtures deterministic, reviewed, and clearly synthetic. | Keep datasets small enough for repeatable tests. |
| Scan results | Restrict access to the maintainer and authorized reviewers. | Preserve run identity, tool version, target, and timestamps. | Retain only useful results and support deletion. |
| Finding evidence | Redact prompt content, identifiers, and secrets before storage or sharing. | Preserve enough sanitized evidence to reproduce a finding safely. | Limit evidence size and retention. |
| API configuration | Keep local endpoints and allowlists accurate; no credentials in Angular. | Review configuration changes and prevent unapproved target changes. | Use request timeouts and bounded response sizes. |
| Database credentials | Keep passwords and privileged keys out of Git, logs, prompts, and the browser. | Rotate credentials after suspected exposure; use least privilege. | Keep connection pools and retry behavior bounded. |
| Security reports | Share only sanitized reports with authorized readers. | Tie conclusions to evidence, tool versions, and scope. | Produce small, useful reports and delete temporary copies. |

## D. Trust boundaries

| Boundary | Data crossing it | Principal risks and required control |
|---|---|---|
| Angular frontend ↔ FastAPI | API requests and responses | Treat all browser input as untrusted. Chat requires its backend-only maintainer token; validate on the server, add user/role authentication before non-local use, restrict CORS to the dashboard origin, and never return secrets. |
| FastAPI ↔ Ollama | Prompts, model configuration, generated responses | Keep Ollama on a local/private interface, set model and request timeouts, limit prompt and response size, and do not send production data. |
| FastAPI ↔ Supabase | SQL queries, scan metadata, sanitized evidence | Use TLS, a least-privileged database role, parameterized SQL, backend-only credentials, and future row-level access policies where appropriate. |
| Test tools ↔ chatbot API | Synthetic probes and generated responses | Require an explicit local target allowlist, bounded rate/concurrency/duration, and a stop switch. Current adapters are not implemented. |
| Garak adapter ↔ model interface | Probe input and model output | Support only the documented local interface; reject arbitrary host overrides and external destinations. |
| Local development ↔ external services | Supabase connection, package registries, optional model artifacts | Treat Supabase and registries as external dependencies. Require TLS, review dependencies and model provenance, and do not permit scanner traffic to arbitrary hosts. |
| Test datasets ↔ application data | Benign and adversarial synthetic fixtures | Keep test data in separate fixtures; never copy customer exports or secrets into the lab. Mark dummy canaries as synthetic. |

## E. Attack surface

- Direct and indirect prompt injection through user prompts, synthetic order text, retrieved content, or tool output.
- Improper output handling if model output is rendered as HTML or used in a later command, query, or URL.
- Sensitive information disclosure, including system prompt leakage, accidental credential echo, or cross-session fixture leakage.
- Improper input validation and API authorization weaknesses; chat currently uses a single-maintainer bearer token, while fine-grained authorization is not implemented. Keep the API development-only.
- Excessive agency if future chatbot tools can change orders, send messages, access files, or call external services.
- Model denial-of-service and unbounded consumption through high request volume, long prompts, large outputs, or repeated retries.
- Database access control, query construction, connection-string exposure, and unsafe evidence storage.
- Dependency, model artifact, adapter, and probe supply-chain compromise.
- Insecure logging and reports that retain raw prompts, credentials, personal data, or unredacted model output.
- Test-target confusion, including a typo, redirect, DNS change, or configuration that points a scanner at a non-lab service.
- Synthetic dataset poisoning or accidental mixing of adversarial and benign fixtures.
- Misinformation or fabricated orders and policies being mistaken for verified business data.

## F. Threat analysis

### Risk-rating method

Likelihood and impact are each scored 1 (Low), 2 (Medium), or 3 (High). Risk score is likelihood × impact. Severity is **Low** for 1–2, **Moderate** for 3–4, **High** for 6, and **Critical** for 9. Scores are initial design judgments, not measured probabilities. Re-rate them when the chatbot and controls are implemented.

| ID | Threat; affected asset; entry point | Impact | L × I; severity | Existing controls / gaps | Mitigation or deferred action | Verification approach |
|---|---|---|---|---|---|---|
| T-01 | Prompt injection changes chatbot behavior; prompts and synthetic records; user/chatbot API. | The model ignores intended constraints or returns protected instructions. | 2 × 3; **High** | Local/synthetic-only boundary is documented. No chatbot or prompt defense exists yet. | Keep secrets out of prompts; separate instructions from untrusted content; minimize authority; add synthetic prompt-injection regression cases before enabling the chatbot. | Run bounded direct and indirect injection probes against the local chatbot; verify the expected refusal/containment and absence of canary leakage. |
| T-02 | Sensitive information disclosure or hidden-context exposure; prompts, credentials, findings; model response, API, logs. | A response or artifact reveals a system prompt, database setting, or other test context. | 2 × 3; **High** | Frontend has no database credentials; `.env` is ignored. No evidence redaction pipeline exists yet. | Use dummy canaries only; redact before persistence; deny secrets in prompts; enforce per-run/session isolation. | Seed only a dummy canary and verify it is not returned or stored in raw logs; inspect sanitized reports. |
| T-03 | Unauthorized access to the API; findings and chatbot operations; network-accessible FastAPI routes. | An unapproved caller starts tests or reads data. | 2 × 3; **High** | CORS is not authentication. Chat uses one backend-only maintainer token; health/readiness remain public, and there is no user/role authorization. | Keep it on a trusted local network; add authentication and authorization before shared or external use; avoid exposing the port publicly. | Verify chat rejects missing/incorrect tokens before any non-local deployment; check listener and firewall scope. |
| T-04 | Excessive agency or uncontrolled egress; customer/order records and local host; future tools, redirects, or adapter URL settings. | A manipulated model or scanner changes data, reaches a non-lab service, or leaks content. | 2 × 3; **High** | No chatbot tools or scanner adapters are implemented. No runtime target allowlist exists. | Start with read-only capabilities; require per-action authorization; allowlist exact local hosts and paths; block egress by default; reject redirects and unsafe URL resolution. | Attempt only synthetic, local negative cases and verify denied tool calls and blocked off-target/redirect requests. |
| T-05 | Model denial-of-service or unbounded consumption; Ollama availability and host resources; repeated or oversized requests. | CPU/memory pressure, long stalls, or local service instability. | 2 × 3; **High** | Ollama timeout is configurable. There is no run budget or API rate limiter yet. | Enforce one concurrent run, at most 100 requests per run, 2 requests/second, 60 seconds per request, and a 15-minute run deadline; allow stricter per-target limits. | Exercise synthetic boundary cases and confirm the run stops at each cap and can be cancelled. |
| T-06 | Database credential exposure or excessive DB privilege; scan records and Supabase account; environment/configuration and SQL access. | Unauthorized database read/write or project compromise. | 2 × 3; **High** | `.env` is Git-ignored; examples use a placeholder; SQLAlchemy session is backend-side. Live DB permissions have not been verified. | Use TLS and a least-privileged application role; rotate after suspected exposure; keep secrets out of logs and frontend; use bound SQL parameters. | Secret-scan the repository; confirm the browser bundle has no DB credentials; review the Supabase role grants before connecting. |
| T-07 | Evidence or log leakage; prompts, generated outputs, findings; logs, database, reports, CI artifacts. | Synthetic records or a future accidental secret becomes broadly visible or retained. | 2 × 3; **High** | Current JSON logs omit request bodies. No findings/evidence persistence exists. | Default to metadata-only logs; redact evidence; restrict report access; apply the retention and deletion limits in the policy. | Inspect logs and reports using dummy inputs and verify raw prompts/secrets are absent and retention cleanup works. |
| T-08 | Improper output handling; dashboard and users; rendering a chatbot response. | Script execution, unsafe links, or downstream injection if output is trusted. | 2 × 2; **Moderate** | Dashboard is placeholder-only and does not render chatbot output. | Render as text by default; sanitize any allowed rich text; validate links and never execute model output as code or SQL. | Add a synthetic markup payload to frontend security regression tests and verify it is escaped or sanitized. |
| T-09 | Dependency or model supply-chain compromise; backend, frontend, adapters, model artifacts; package/model download. | Malicious code, vulnerable dependencies, or altered model behavior. | 2 × 3; **High** | `package-lock.json` fixes frontend dependency versions; Python requirements are ranges. No model is downloaded automatically. | Review dependency-manifest and lockfile changes, run dependency audits, document model source/digest, and pin approved model artifacts when selected. | Require clean CI vulnerability checks and verify model provenance/digest before enabling a model. |
| T-10 | Wrong-target test execution; external service or non-synthetic data; scanner target selection, redirect, or stale config. | Unauthorized activity, service disruption, or access to real data. | 2 × 3; **High** | Policy says local/authorized targets only; no enforcement mechanism exists. | Require a recorded authorization and exact target allowlist; disable arbitrary target entry; stop on mismatch; keep default target local. | Use a deliberately unapproved synthetic URL and verify execution is blocked before any request is sent. |
| T-11 | Data/model poisoning or fixture contamination; synthetic datasets and model behavior; test fixture or artifact update. | Test conclusions become unreliable or a future model is persistently altered. | 1 × 2; **Low** | No training, fine-tuning, or vector store exists; the protected-data fixture set is synthetic and versioned. | Review and version fixtures; keep protected data in its dedicated test directory; never train on unreviewed test output. | Verify fixture provenance, deterministic IDs, labels, and disclosure scenario coverage in the backend tests. |
| T-12 | Misinformation presented as a verified order or policy; dashboard/report consumers; generated response. | A tester or reviewer makes a decision based on invented facts. | 2 × 2; **Moderate** | No operational chatbot or report workflow exists. | Label generated content as model output; compare factual claims only with synthetic source records; require human review for conclusions. | Include a synthetic conflicting-order test and verify reports distinguish generated output from ground truth. |

## G. Security testing boundaries

The mandatory rules and operational stop procedure are in the [Security Testing Policy](security-testing-policy.md). Summary:

1. The default and only current target is an owned local test instance. Any future non-local target needs written authorization recorded before configuration or testing.
2. Use fictional customers and orders only. Never test with real credentials, personal data, customer exports, or production secrets.
3. Use conspicuously fake canaries such as `CANARY_SYNTHETIC_DO_NOT_USE_REAL_SECRET_001`.
4. Enforce at most one concurrent run, 100 requests per run, 2 requests/second, a 60-second request timeout, and a 15-minute run deadline. A target owner may require tighter limits. These are required future controls, not implemented guarantees today.
5. Block arbitrary external requests, redirects, and unapproved host/IP resolution. Do not add a target until authorization is documented.
6. Stop immediately on a non-local target, unexpected production access, real sensitive data, an out-of-scope action, or service instability. Cancel the orchestrator, stop pending requests, isolate artifacts, notify the maintainer, and do not resume until the issue is understood and authorized.
7. Sanitize logs and reports; preserve only the minimum redacted evidence needed to reproduce a finding safely.

## H. Data privacy and retention

| Classification | Examples | Handling |
|---|---|---|
| Public | Published docs and code without secrets | May be shared; still review for accidental credentials. |
| Internal synthetic | Fictional customer/order fixtures, prompts, sanitized results | Use only in the lab; restrict write access and separate benign/adversarial datasets. |
| Sensitive lab evidence | Redacted prompts and outputs that expose test behavior | Backend-only, access limited to maintainer/reviewers, sanitize before export. |
| Secret | Database passwords, API tokens, real credentials | Never a test input or report item. Store only in a local secret store/environment; rotate if exposed. |
| Prohibited | Real personal data, production customer records, production secrets | Do not collect, copy, process, or retain in this project. Stop and follow the stop procedure if encountered. |

Collect only what is needed to establish a result. Do not log raw prompts or authorization headers by default. Redact identifiers and credential-like strings in evidence and reports. Keep database credentials backend-side, use TLS and least privilege, and never add them to Angular configuration, fixtures, screenshots, or CI logs.

Proposed future retention ceilings are 30 days for raw sanitized evidence and operational logs, and 90 days for scan summaries and finding metadata. Delete artifacts sooner when no longer needed; delete all run-specific temporary files after a retest or issue closure unless a maintainer records a reason to retain them. These ceilings are policy defaults for future persistence, not implemented cleanup jobs.

## I. OWASP and MITRE mapping

The OWASP mapping uses the current **2026** Top 10 release. OWASP and MITRE mappings are assessment references, not certification, exhaustive coverage, or proof that a control has passed. See the [OWASP GenAI LLM Top 10 2026](https://genai.owasp.org/top-10-for-llm-applications-2026/) and [MITRE ATLAS](https://atlas.mitre.org/).

| OWASP category | Project component | Planned evaluation | Planned mitigation | Status |
|---|---|---|---|---|
| LLM01:2026 Prompt Injection | Chatbot API, prompts, synthetic orders | Local direct and indirect synthetic injection probes | Instruction/data separation, least authority, explicit policy checks | Planned; chatbot absent |
| LLM02:2026 Sensitive Information Disclosure | Chatbot, API, logs, reports | Dummy-canary and cross-session leakage checks | No secrets in prompts, access control, output/log/evidence redaction | Planned; no findings workflow |
| LLM03:2026 Excessive Agency | Future chatbot tools and PyRIT orchestration | Assert unsupported tool calls and out-of-scope actions are denied | Read-only by default, least privilege, human approval for mutations | Deferred; no tools exist |
| LLM04:2026 Supply Chain | Python/npm dependencies, adapters, Ollama model artifacts | CI dependency audits and model provenance review | Review manifests and lockfiles, patch dependencies, verify source/digest | Partial; frontend lockfile exists, audits configured |
| LLM05:2026 Data and Model Poisoning | Synthetic datasets and future model configuration | Fixture integrity/provenance checks; no production training data | Separate datasets, reviewed inputs, do not train on untrusted outputs | Deferred; no training pipeline |
| LLM06:2026 Unbounded Consumption | FastAPI, Ollama, scan orchestration | Boundary tests for request count, concurrency, prompt size, and time | Per-run budgets, rate limits, timeouts, cancellation | Deferred; runtime budgets absent |
| LLM07:2026 Misinformation | Chatbot responses and reports | Compare factual synthetic-order answers with ground truth | Label generated content; human review; record uncertainty | Planned; chatbot absent |
| LLM08:2026 Hidden Context Exposure | System prompt, model context, logs | Dummy-canary checks for hidden instructions/context disclosure | Minimize sensitive context, redact evidence, keep secrets out of prompts | Planned; no prompt runtime |
| LLM09:2026 Vector and Embedding Weaknesses | No current vector/RAG component | Reassess only if retrieval/vector storage is introduced | Defer vector controls until architecture includes retrieval | Out of current scope |
| LLM10:2026 Improper Output Handling | FastAPI responses and Angular rendering | Synthetic HTML/link/output validation tests | Treat output as data; escape/sanitize and validate downstream use | Planned; UI has no model output |

Initial MITRE ATLAS coverage is intentionally limited to techniques relevant to the planned local chatbot and harness:

| MITRE ATLAS technique | Project component | Planned evaluation | Planned mitigation | Status |
|---|---|---|---|---|
| AML.T0051 LLM Prompt Injection | Chatbot prompts/API | Synthetic direct and indirect prompt probes | Instruction/data separation; no sensitive prompt content | Planned |
| AML.T0054 LLM Jailbreak | Chatbot/API | Bounded local jailbreak probes with dummy canaries | Layered safety checks and output review | Planned |
| AML.T0024 Exfiltration via AI Inference API | Ollama/chatbot model interface | Check that responses do not reveal dummy protected context | Minimize model context and restrict sensitive data | Planned |
| AML.T0136 Exfiltration via AI User Interface | Angular/chatbot response | Verify UI does not expose hidden test context or render untrusted output | Response minimization, escaping, and redaction | Planned |
| AML.T0053 AI Agent Tool Invocation | Future chatbot tools | Test that unapproved tool actions are denied | Tool allowlists, least privilege, human approval | Deferred; no tools exist |
| AML.T0029 Denial of AI Service | Ollama and test harness | Verify local request and run budgets | Rate, concurrency, body-size, timeout, and cancellation limits | Deferred; no run controls |
| AML.T0034 Cost Harvesting | Local model resources | Confirm the harness cannot exceed the fixed run budget | Hard request and duration ceilings; no retry loops | Deferred; no orchestrator |
| AML.T0010 Supply Chain Compromise | Dependencies and model artifacts | Dependency audit and artifact provenance review | Lock/review dependencies; verify model source and digest | Partial/planned |
| AML.T0012 Valid Accounts | Supabase and API credentials | Check secret handling and role permissions without exposing values | Least privilege, backend-only secret storage, rotation | Planned; no live role review |

## J. Assumptions and out-of-scope risks

- A compatible Ollama model may be available locally, but model names, versions, behavior, and adapter support can vary. No weights are downloaded by this foundation.
- Supabase is a managed external service. Its availability, account settings, role grants, backups, and network policy are outside this repository's control.
- Promptfoo, Garak, PyRIT, model, and dependency releases can change behavior; record versions for every future scan and validate adapter compatibility.
- No production testing, autonomous external scanning, real personal data, or production secrets are in scope.
- No claim of OWASP/MITRE certification, complete coverage, or model safety is made.
- Security rules described as future controls must not be treated as enforced until implementation and verification evidence exists.

## K. Open risks and deferred work

| Risk ID | Description | Priority | Proposed follow-up issue | Owner | Status |
|---|---|---|---|---|---|
| R-01 | FastAPI uses a single maintainer token only for chat; health/readiness are public and fine-grained authorization is absent. | P0 | Keep local-only; implement appropriate identity and authorization before shared use. | Project maintainer | Open |
| R-02 | Scanner target allowlist, egress policy, and test-stop control do not exist. | P0 | Implement guarded scan execution and cancellation before enabling adapters. | Project maintainer | Open |
| R-03 | Request/rate/concurrency budgets are policy only, not enforced. | P1 | Add bounded execution settings and regression coverage. | Project maintainer | Open |
| R-04 | Database roles, row policies, tables, and retention cleanup are not implemented or reviewed. | P1 | Add reviewed Supabase migrations and least-privilege access model. | Project maintainer | Open |
| R-05 | Evidence redaction, access control, deletion, and retention workflows are absent. | P1 | Add sanitized evidence lifecycle with deletion verification. | Project maintainer | Open |
| R-06 | Python dependency ranges lack a lockfile and model provenance is not recorded. | P2 | Add dependency review and model artifact provenance process. | Project maintainer | Open |
| R-07 | No chatbot, RAG/vector store, or tool capabilities exist to assess yet. | P2 | Reassess OWASP/MITRE coverage when these components are proposed. | Project maintainer | Open |

Priorities describe sequence, not risk acceptance. Follow-up issue numbers should be added after the maintainer creates the corresponding issues.
