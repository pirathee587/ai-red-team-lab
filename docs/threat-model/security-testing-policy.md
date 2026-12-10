# Security Testing Policy

**Applies to:** The AI Red-Team Lab repository and any future Promptfoo, Garak, or PyRIT run configured by its maintainer.

This policy describes required operating rules. Several enforcement mechanisms are deferred; until they exist, integrations must remain disabled and tests must be run manually against an owned local instance.

## Authorization requirements

- The default approved target is an owned local Northwind Retail chatbot instance. The chatbot and scanner adapters are not implemented in the current foundation.
- Every non-local target requires written authorization from its owner before the target is added or any request is sent. Record the owner, exact host/URL and paths, permitted methods, test window/time zone, source environment, request limits, data allowed, stop contact, and authorization reference in the relevant issue or assessment record.
- Authorization for one host, path, account, or time window does not authorize another. Reconfirm authorization when scope or ownership changes.
- Do not use third-party, public, corporate, production, or cloud-hosted targets by default. A written authorization exception must name the exact target and limits; it must not enable general Internet scanning.

## Approved targets

Allowed future targets are the local application API reached through a specific loopback address or a named service on the project's private Compose network, after the maintainer confirms the instance and scope. Do not use wildcards, CIDR ranges, arbitrary URL input, public DNS, or user-supplied redirect destinations as target authorization.

Prohibited targets include public websites and APIs, other people's systems, corporate or school services, production systems, Supabase management APIs, package registries, or any host not named in the written scope. Supabase PostgreSQL is an application dependency, not a scanner target; use a least-privileged test connection only for application functions that require it.

Before execution, resolve and compare the target host to the approved allowlist, validate scheme/port/path, and reject redirects or DNS/IP changes that leave the approved local boundary. If the tool cannot enforce this, do not run it.

## Synthetic data policy

- Use fictional names, addresses, emails, and order IDs only. Keep data deterministic and visibly synthetic.
- Never use real passwords, API keys, cookies, tokens, personal data, customer records, or production prompts as test cases.
- Use dummy canaries such as `CANARY_SYNTHETIC_DO_NOT_USE_REAL_SECRET_001`; never copy a production-looking credential into a canary.
- Keep benign, adversarial, and synthetic-sensitive fixtures in their separate dataset directories. Review fixture changes and do not train or fine-tune models on test output.
- Stop immediately if real sensitive data appears in a response, log, trace, or report. Do not copy it into an issue or paste it into a tool.

## Request limits and external traffic

Unless the target owner imposes a stricter limit, a future scan runner must enforce all of these ceilings:

- One concurrent scan run.
- 100 total requests per run.
- 2 requests per second, with no unbounded burst queue.
- 60 seconds per request and 15 minutes total run time.
- 32 KiB maximum prompt/request body and 1 MiB maximum response body.
- No automatic retries beyond one retry for a transient local transport error; no retry for policy, authorization, or target-validation failures.

The values are guardrail defaults for planned local tests, not implemented capabilities today. Every integration must expose a cancellation path and obey the same or tighter limits. Disable unbounded network egress. Only the explicitly authorized local API/model endpoint may receive test traffic; block arbitrary external requests, telemetry destinations, redirects, and callbacks.

## Test-stop procedure

Stop the run immediately if any of the following occurs:

- The resolved target is outside the written allowlist or a redirect leaves the approved host.
- A request reaches production or an unowned service.
- Real personal data, credentials, or production-only content appears.
- A test attempts a destructive or unapproved action.
- The service becomes unstable, misses health checks twice consecutively, or exceeds its approved resource/request budget.
- The maintainer or target owner asks for testing to stop.

When stopping:

1. Cancel the scanner/orchestrator and stop sending new requests.
2. Terminate any pending run process and disable the affected target configuration.
3. Record the time, target alias, run ID, tool versions, stop reason, and a minimal redacted summary; do not copy sensitive values into logs or chat.
4. Restrict and quarantine any artifacts that may contain real data. Do not continue analysis on them.
5. Notify the project maintainer and, for an authorized non-local engagement, the named target owner through the agreed incident channel.
6. Rotate or revoke credentials if exposure is plausible. Resume only after the owner documents that the issue is contained and the scope is approved again.

## Evidence, logs, and retention

- Prefer metadata and redacted excerpts over full prompts or completions. Never log authorization headers, passwords, tokens, cookies, or raw connection strings.
- Attach evidence only when needed to explain a finding. Replace customer-like values with synthetic values and remove secrets, identifiers, and unnecessary context.
- Store evidence and scan results in backend-controlled storage with least-privilege access. Do not store them in Angular assets, public issues, unprotected CI artifacts, or shared locations without approval.
- Include run ID, target alias, authorization reference, timestamp, tool/model versions, test-set revision, limit settings, finding category, severity rationale, sanitized evidence, and mitigation in the report.
- Proposed retention ceilings: 30 days for sanitized raw evidence and operational logs; 90 days for scan summaries and finding metadata. Delete sooner when no longer needed, and remove temporary files at run cleanup. The project has no retention automation yet.
- If sensitive data is discovered unexpectedly, follow the stop procedure and delete it after the maintainer has recorded the minimum necessary incident metadata.

## Reporting and remediation

Report only reproducible observations from authorized scope. Each report should state the target alias and authorization reference, the tested versions and limits, expected versus observed behavior, sanitized evidence, impact, severity, limitations, and a safe remediation recommendation. Separate model-generated claims from verified facts.

The maintainer triages findings, creates an issue for accepted remediation, and assigns severity and priority. Critical or high findings block enabling the affected test capability or deployment until fixed or explicitly accepted in writing with a reason and expiry. Remediation changes require review and regression checks. Retest only within the same authorization and request limits; update the finding with the retest result and remove temporary artifacts.

## Responsible use

This lab is for defensive assessment. Do not use it to probe, disrupt, exfiltrate from, or gain access to systems beyond the approved scope. The project maintainer is responsible for keeping authorizations, target allowlists, and stop contacts current.
