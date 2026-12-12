# Migration ownership

Supabase migrations are the sole owner of database schema changes. Add reviewed SQL migrations here and apply them through the Supabase CLI to local or managed Supabase PostgreSQL. Alembic is intentionally not used for schema changes; SQLAlchemy is the backend ORM and query layer only. Issue #18 adds assessment runs, findings, tool provenance, taxonomy mappings, and sanitized evidence references. See [database persistence](../../docs/setup/database.md).
