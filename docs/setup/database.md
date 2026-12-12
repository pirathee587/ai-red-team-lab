# PostgreSQL persistence

Issue #18 persists sanitized assessment runs, normalized findings, tool provenance,
taxonomy mappings, and evidence references. Supabase CLI SQL migrations remain the
sole schema owner; SQLAlchemy models and repositories are the application query/write
layer. Production remains Supabase-managed PostgreSQL.

## Local PostgreSQL setup

The repository does not add a second PostgreSQL Docker service. Use the existing
Supabase CLI project for local PostgreSQL:

```sh
supabase start
supabase db reset
```

Set `DATABASE_URL` to the local least-privileged application connection string, or
use `SUPABASE_DATABASE_URL` for managed Supabase. The backend prefers `DATABASE_URL`.
Never commit `.env` or credentials. Pool settings are `DATABASE_POOL_SIZE` (5),
`DATABASE_MAX_OVERFLOW` (5), and `DATABASE_POOL_TIMEOUT` (30 seconds).

## Schema and relationships

Migration `20261212000100_assessment_persistence.sql` creates `assessment_runs`,
`findings`, `tool_provenance`, `taxonomy_mappings`, and `evidence_references`.
Findings, provenance, mappings, and evidence cascade through explicit foreign keys.
Raw prompts, responses, transcripts, secrets, and unrestricted scanner output are not
stored. The current local ownership model uses a trusted opaque `owner_id`; full
authentication and multi-user authorization remain future work.

## Transactions and queries

`persist_run_and_finding()` owns one explicit transaction for a new run and finding;
exceptions roll back all related writes. Run transitions are bounded:
`pending → running → completed|failed|cancelled`; terminal states cannot reopen.
Summaries are redacted before persistence. Finding pagination is 1-based with page
size 1–100, stable `created_at DESC, id DESC` ordering, and optional severity/status
filters. Indexes cover owner/status run queries, run/severity/status finding queries,
provenance, and evidence lookup.

## Migration, retention, and recovery

Use `supabase db reset` for a fresh local database and the reviewed Supabase migration
workflow for managed upgrades. Back up before upgrades. The migration is additive and
deterministic; reverse statements are documented as manual rollback only, after a
backup, dropping child tables before parents. Do not edit applied migrations or run
automatic destructive cleanup. Runs retain sanitized summaries by default; deleting a
run intentionally cascades to its findings, provenance, mappings, and evidence
references. Evidence expiry requires an explicit audited maintenance operation.

## Testing boundary

Repository unit tests use isolated SQLite only for ORM/transaction behavior and do not
claim PostgreSQL acceptance. Migration/integration acceptance requires a running local
Supabase PostgreSQL instance and must be reported separately. The default backend suite
needs no database, credentials, network, or Supabase.
