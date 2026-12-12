-- Issue #18: sanitized assessment runs and normalized findings.
-- Apply with: supabase db reset (fresh) or supabase migration up (upgrade).
-- Rollback: use the documented reverse statements only after an explicit backup.
create extension if not exists pgcrypto;

create table if not exists assessment_runs (
  id uuid primary key default gen_random_uuid(),
  owner_id varchar(160) not null,
  status varchar(20) not null check (status in ('pending','running','completed','failed','cancelled')),
  target_id varchar(120) not null,
  started_at timestamptz,
  completed_at timestamptz,
  created_at timestamptz not null,
  updated_at timestamptz not null,
  schema_version varchar(20) not null default '1.0',
  configuration_summary jsonb not null default '{}'::jsonb,
  summary jsonb,
  error_code varchar(80),
  check (completed_at is null or started_at is null or completed_at >= started_at)
);

create table if not exists findings (
  id uuid primary key,
  assessment_run_id uuid not null references assessment_runs(id) on delete cascade,
  title varchar(200) not null,
  description text not null,
  category varchar(120) not null,
  subcategory varchar(120),
  severity varchar(20) not null check (severity in ('critical','high','medium','low','informational')),
  confidence varchar(20) not null check (confidence in ('high','medium','low')),
  status varchar(30) not null check (status in ('open','confirmed','suspected','false_positive','resolved','accepted_risk')),
  source_tool varchar(30) not null check (source_tool in ('promptfoo','garak','pyrit','custom')),
  first_detected_at timestamptz not null,
  last_observed_at timestamptz not null,
  schema_version varchar(20) not null default '1.0',
  remediation text,
  created_at timestamptz not null,
  updated_at timestamptz not null,
  check (last_observed_at >= first_detected_at)
);

create table if not exists tool_provenance (
  id uuid primary key default gen_random_uuid(),
  finding_id uuid not null unique references findings(id) on delete cascade,
  source_tool_version varchar(80),
  source_finding_id varchar(160),
  source_result_id varchar(160) not null,
  target_identifier varchar(200) not null,
  model_name varchar(160),
  model_version_or_digest varchar(200),
  adapter_name varchar(120) not null,
  adapter_version varchar(40) not null,
  detected_at timestamptz not null,
  normalized_at timestamptz not null,
  original_category varchar(120) not null,
  metadata jsonb not null default '{}'::jsonb
);

create table if not exists evidence_references (
  id uuid primary key default gen_random_uuid(),
  finding_id uuid not null references findings(id) on delete cascade,
  evidence_type varchar(60) not null,
  sanitization_status varchar(30) not null check (sanitization_status = 'sanitized'),
  storage_reference varchar(240) not null check (storage_reference like 'evidence://%'),
  created_at timestamptz not null,
  retention_expires_at timestamptz
);

create table if not exists taxonomy_mappings (
  id uuid primary key default gen_random_uuid(),
  finding_id uuid not null references findings(id) on delete cascade,
  framework_id varchar(40) not null check (framework_id in ('owasp_llm','mitre_atlas')),
  framework_name varchar(120) not null,
  framework_version varchar(40) not null,
  identifier varchar(40) not null,
  mapping_confidence varchar(20) not null check (mapping_confidence in ('high','medium','low')),
  rationale varchar(500) not null,
  provenance varchar(30) not null check (provenance in ('tool_provided','adapter_derived','manually_reviewed'))
);

create index if not exists ix_assessment_runs_owner_created on assessment_runs(owner_id, created_at desc);
create index if not exists ix_assessment_runs_status_created on assessment_runs(status, created_at desc);
create index if not exists ix_findings_run_created on findings(assessment_run_id, created_at desc);
create index if not exists ix_findings_severity_created on findings(severity, created_at desc);
create index if not exists ix_findings_status_created on findings(status, created_at desc);
create index if not exists ix_tool_provenance_source_tool on tool_provenance(source_result_id);
create index if not exists ix_evidence_finding on evidence_references(finding_id);

-- Rollback (manual, after backup):
-- drop table if exists taxonomy_mappings;
-- drop table if exists evidence_references;
-- drop table if exists tool_provenance;
-- drop table if exists findings;
-- drop table if exists assessment_runs;
