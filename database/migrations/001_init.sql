-- Japan-Ready AI — initial schema (Supabase / PostgreSQL 15+)
-- Apply with: supabase db push   (or paste into the Supabase SQL editor)
--
-- Two layers:
--   1. `documents`  — JSON documents written by the API today (fast to ship).
--   2. Relational tables — the target model for reporting, the CRM view and
--      the learning loop. Every prospect claim links to an evidence row.

create extension if not exists vector;      -- pgvector, for research retrieval
create extension if not exists pgcrypto;    -- gen_random_uuid()

-- ---------------------------------------------------------------- 1. documents
create table if not exists documents (
  id          text primary key,
  kind        text not null check (kind in ('project','run','response')),
  body        jsonb not null,
  created_at  timestamptz not null default now(),
  updated_at  timestamptz not null default now()
);
create index if not exists documents_kind_idx on documents(kind);

-- ---------------------------------------------------------------- 2. relational
create type verification_status as enum ('verified','inferred','unknown','rejected');
create type outreach_status     as enum ('draft','approved','sent','replied','declined');
create type buyer_outcome       as enum ('positive','neutral','negative','no_reply');

create table companies (
  id            uuid primary key default gen_random_uuid(),
  owner_id      uuid not null default auth.uid(),
  name          text not null,
  country       text not null default 'Romania',
  sector        text,
  profile       text,
  website       text,
  is_illustrative boolean not null default false,
  created_at    timestamptz not null default now()
);

create table products (
  id             uuid primary key default gen_random_uuid(),
  company_id     uuid not null references companies(id) on delete cascade,
  name           text not null,
  description    text,
  category       text,
  certifications text[] default '{}',
  price_range    text,
  shelf_life     text,
  created_at     timestamptz not null default now()
);

create table prospects (
  id                   uuid primary key default gen_random_uuid(),
  company_id           uuid not null references companies(id) on delete cascade,
  name                 text not null,
  url                  text,
  sector               text,
  channel_type         text,
  location             text,
  discovery_source_url text,           -- where we found them; required for real prospects
  is_illustrative      boolean not null default false,
  created_at           timestamptz not null default now(),
  constraint real_prospects_need_source
    check (is_illustrative or discovery_source_url is not null)
);

create table evidence (
  id            uuid primary key default gen_random_uuid(),
  prospect_id   uuid references prospects(id) on delete cascade,
  claim         text not null,
  status        verification_status not null,
  source_url    text,
  source_title  text,
  excerpt       text check (char_length(excerpt) <= 300),
  retrieved_at  timestamptz,
  produced_by   text not null,
  note          text,
  created_at    timestamptz not null default now(),
  -- The core promise, enforced by the database itself:
  constraint verified_needs_source
    check (status <> 'verified' or (source_url is not null and excerpt is not null))
);
create index evidence_prospect_idx on evidence(prospect_id);

create table matches (
  id           uuid primary key default gen_random_uuid(),
  product_id   uuid not null references products(id) on delete cascade,
  prospect_id  uuid not null references prospects(id) on delete cascade,
  p_score smallint, c_score smallint, m_score smallint,
  d_score smallint, r_score smallint, e_score smallint,
  score        numeric(5,1) not null,
  tier         text not null check (tier in ('high','medium','review')),
  rationale    text,
  missing_information text[] default '{}',
  created_at   timestamptz not null default now()
);

create table outreach (
  id            uuid primary key default gen_random_uuid(),
  prospect_id   uuid not null references prospects(id) on delete cascade,
  subject_ja    text not null,
  body_ja       text not null,
  back_translation_en text,
  status        outreach_status not null default 'draft',
  approved_by   text,
  approved_at   timestamptz,
  created_at    timestamptz not null default now(),
  constraint approval_recorded check (status = 'draft' or approved_by is not null)
);

create table buyer_responses (
  id           uuid primary key default gen_random_uuid(),
  outreach_id  uuid not null references outreach(id) on delete cascade,
  outcome      buyer_outcome not null,
  notes        text,
  recorded_at  timestamptz not null default now()
);

-- Research retrieval: chunks of fetched pages with embeddings (Fireworks embeddings).
-- Set the dimension to match the embedding model you choose.
create table source_chunks (
  id          uuid primary key default gen_random_uuid(),
  prospect_id uuid references prospects(id) on delete cascade,
  source_url  text not null,
  chunk       text not null,
  embedding   vector(768),
  created_at  timestamptz not null default now()
);
create index source_chunks_embedding_idx on source_chunks using hnsw (embedding vector_cosine_ops);

-- ---------------------------------------------------------------- 3. security
-- Row Level Security: each user only sees their own companies and everything below them.
alter table companies       enable row level security;
alter table products        enable row level security;
alter table prospects       enable row level security;
alter table evidence        enable row level security;
alter table matches         enable row level security;
alter table outreach        enable row level security;
alter table buyer_responses enable row level security;
alter table source_chunks   enable row level security;
alter table documents       enable row level security;   -- server (service key) only

create policy own_companies on companies for all using (owner_id = auth.uid()) with check (owner_id = auth.uid());
create policy own_products on products for all
  using (exists (select 1 from companies c where c.id = company_id and c.owner_id = auth.uid()));
create policy own_prospects on prospects for all
  using (exists (select 1 from companies c where c.id = company_id and c.owner_id = auth.uid()));
create policy own_evidence on evidence for all
  using (exists (select 1 from prospects p join companies c on c.id = p.company_id
                 where p.id = prospect_id and c.owner_id = auth.uid()));
create policy own_matches on matches for all
  using (exists (select 1 from prospects p join companies c on c.id = p.company_id
                 where p.id = prospect_id and c.owner_id = auth.uid()));
create policy own_outreach on outreach for all
  using (exists (select 1 from prospects p join companies c on c.id = p.company_id
                 where p.id = prospect_id and c.owner_id = auth.uid()));
create policy own_responses on buyer_responses for all
  using (exists (select 1 from outreach o join prospects p on p.id = o.prospect_id
                 join companies c on c.id = p.company_id where o.id = outreach_id and c.owner_id = auth.uid()));
create policy own_chunks on source_chunks for all
  using (exists (select 1 from prospects p join companies c on c.id = p.company_id
                 where p.id = prospect_id and c.owner_id = auth.uid()));
