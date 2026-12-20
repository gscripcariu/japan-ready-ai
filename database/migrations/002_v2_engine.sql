-- Japan-Ready OS v2 — durable task engine storage (Supabase / PostgreSQL 15+)
-- Used by core/store.py::SupabaseStore through PostgREST with the SERVICE key (server-side only).
-- Apply with: supabase db push   (or paste into the Supabase SQL editor)
--
-- Design
--   * Bodies are jsonb documents validated by the Pydantic models in core/contracts.py.
--   * Columns duplicated out of the body (status, attempts, claimed_until, …) exist for filtering and for the
--     atomic task claim: PATCH v2_tasks?job_id=eq.J&key=eq.K&status=eq.pending&attempts=eq.N
--     (Prefer: return=representation) only matches the row in the state the worker observed.
--   * RLS is enabled with NO policies: anon/authenticated roles see nothing; the service role bypasses RLS.

-- ---------------------------------------------------------------- projects
create table if not exists v2_projects (
  id          text primary key,
  body        jsonb not null,
  created_at  timestamptz not null default now()
);
create index if not exists v2_projects_created_idx on v2_projects (created_at desc);

-- ---------------------------------------------------------------- jobs
create table if not exists v2_jobs (
  id          text primary key,
  project_id  text not null references v2_projects(id) on delete cascade,
  status      text not null check (status in ('queued','running','completed','failed')),
  body        jsonb not null,
  created_at  timestamptz not null default now(),
  updated_at  timestamptz not null default now()
);
create index if not exists v2_jobs_project_idx on v2_jobs (project_id, created_at desc);
create index if not exists v2_jobs_active_idx on v2_jobs (status) where status in ('queued','running');

-- ---------------------------------------------------------------- tasks (the DAG)
create table if not exists v2_tasks (
  job_id         text not null references v2_jobs(id) on delete cascade,
  key            text not null,
  kind           text not null,
  status         text not null check (status in ('pending','running','done','failed','skipped')),
  attempts       integer not null default 0 check (attempts >= 0),
  claimed_until  timestamptz,
  body           jsonb not null,
  ord            bigint generated always as identity,   -- insertion order for stable listing
  created_at     timestamptz not null default now(),
  updated_at     timestamptz not null default now(),
  primary key (job_id, key)
);
create index if not exists v2_tasks_job_ord_idx on v2_tasks (job_id, ord);
create index if not exists v2_tasks_claimable_idx on v2_tasks (job_id, status) where status in ('pending','running');

-- ---------------------------------------------------------------- artifacts
create table if not exists v2_artifacts (
  job_id      text not null references v2_jobs(id) on delete cascade,
  kind        text not null,
  key         text not null,
  data        jsonb not null,
  ord         bigint generated always as identity,
  updated_at  timestamptz not null default now(),
  primary key (job_id, kind, key)
);
create index if not exists v2_artifacts_job_kind_idx on v2_artifacts (job_id, kind, ord);

-- ---------------------------------------------------------------- events (append-only console log)
-- seq is a global identity: strictly increasing, hence strictly increasing per job as the contract requires.
create table if not exists v2_events (
  seq       bigint generated always as identity primary key,
  job_id    text not null references v2_jobs(id) on delete cascade,
  at        timestamptz not null default now(),
  level     text not null default 'info' check (level in ('info','warn','error')),
  agent     text not null default '',
  task_key  text,
  message   text not null
);
create index if not exists v2_events_job_seq_idx on v2_events (job_id, seq);

-- ---------------------------------------------------------------- security
alter table v2_projects  enable row level security;
alter table v2_jobs      enable row level security;
alter table v2_tasks     enable row level security;
alter table v2_artifacts enable row level security;
alter table v2_events    enable row level security;
-- Intentionally no policies: only the server (service role) reads or writes these tables.
revoke all on v2_projects, v2_jobs, v2_tasks, v2_artifacts, v2_events from anon, authenticated;
