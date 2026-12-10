# Migration ownership

Supabase migrations are the sole owner of database schema changes. Add reviewed SQL migrations here and apply them through the Supabase CLI to the managed Supabase PostgreSQL project. Alembic is intentionally not used for schema changes; SQLAlchemy is the backend ORM and query layer only. The future `scan_runs`, `findings`, `finding_evidence`, and `retest_history` tables are not created in the foundation task.
