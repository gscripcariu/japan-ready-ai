# Architecture

## 1. The big picture

```mermaid
flowchart TB
  subgraph UI["Web app — Next.js + TypeScript + Tailwind"]
    A1[Onboarding] --> A2[Dashboard / pipeline] --> A3[Prospect dossier] --> A4[Japanese proposal]
  end
  UI -- REST/JSON --> API
  subgraph API["API — FastAPI (apps/api)"]
    E1[/projects/] --- E2[/runs/] --- E3[/proposals: approve · response/] --- E4[/report.md/]
  end
  API --> ORCH
  subgraph ORCH["AI orchestration (agents/)"]
    O[Lead Orchestrator] --> PA[Product Analyst] --> MR[Market Researcher] --> BD[Buyer Discovery]
    BD --> BI[Buyer Intelligence] --> MM[Matchmaking] --> LO[Japanese Localization]
    LO --> SIM[Buyer Simulation] --> QA[Quality Assurance]
  end
  ORCH --> FW[(Fireworks AI inference<br/>JSON-schema outputs)]
  ORCH --> RS[(Research: search adapters,<br/>page fetcher, excerpt verifier)]
  API --> DB[(Storage: local JSON or<br/>Supabase Postgres + pgvector)]
```

**Plain-language summary:** the web app talks to the API; the API asks the orchestrator to run seven
specialised agents in a fixed order; agents call Fireworks for language work and the research layer for
facts; results are saved and shown with their evidence.

## 2. Why "workflows", not free-roaming agents

Each agent is a small function with a **typed input** and a **validated JSON output** (Pydantic). The
orchestrator calls them in a known order. This gives us:

- **Predictability** — the same input produces the same sequence of steps, which judges can watch.
- **Testability** — each agent can be tested alone; the whole pipeline runs offline in mock mode.
- **Safety** — no agent can wander off, send email or invent steps.

**Per-prospect work runs in parallel and in isolation** (research, scoring and proposals use a thread pool of 4).
One unreachable website or one malformed model answer degrades that prospect only — it becomes an honest
"research could not be completed" dossier and a next action — while the rest of the run continues. Only the core
steps (product analysis, discovery) are fatal, because without them there is nothing truthful to show.

**Long runs happen in the background.** In live mode `POST /projects/{id}/runs` returns at once with
`status: "running"`; the orchestrator saves after every step and the web app polls `GET /runs/{id}` every
2 seconds to animate the agent trace. Every model call is recorded in `run.telemetry` (agent, model, latency,
tokens) for the technology panel.

See [ADR-0001](adr/0001-workflow-agents.md).

## 3. The agents and their contracts

| Agent | File | Input | Output (schema in `core/schemas.py`) | Uses |
|---|---|---|---|---|
| Lead Orchestrator | `agents/orchestrator.py` | `Project` | `PipelineRun` (+ step log) | all below |
| Product Analyst | `product_analyst.py` | company + product | `ProductIntelligence` | Fireworks |
| Market Researcher | `market_researcher.py` | category + intelligence | `MarketEvidence` | search + Fireworks + verifier |
| Buyer Discovery | `buyer_discovery.py` | category + intelligence | `list[ProspectCandidate]` | search + Fireworks + **grounding gate** |
| Buyer Intelligence | `buyer_intelligence.py` | candidate | `ProspectDossier` | multi-page fetcher (home + 会社概要/事業内容/取扱商品 pages) + Fireworks + **excerpt verifier** |
| Matchmaking | `matchmaking.py` | intelligence + dossier | `MatchResult` | Fireworks (5 factors) + code (E + final score) |
| Japanese Localization | `localization.py` | company, product, dossier, match | `Proposal` | Fireworks (optional dedicated model) + **letter checks** (`core/japanese_checks.py`) |
| Buyer Simulation | `buyer_simulation.py` | intelligence + dossier | `list[SimulatedObjection]` | Fireworks |
| Quality Assurance | `quality_assurance.py` | dossiers, proposals, market | `QAReport` | **deterministic rules only** |

### The trust mechanics, in one table

| Danger | Where it is stopped |
|---|---|
| Model invents a company | `ground_picks()` keeps only picks that point at a real search result; QA fails any real prospect without a discovery source; DB constraint `real_prospects_need_source` |
| Model claims a fact the website does not say | `verify_excerpt()` — the quoted excerpt must literally appear (after Unicode NFKC normalisation) in the fetched page, else the claim becomes *Needs verification* |
| Model inflates the score | Evidence quality (E) and the final weighted score are computed in `core/scoring.py`, never by the model |
| Model scores a prospect it knows nothing about | With zero verified facts, every model-rated factor is capped at 40 in code (`matchmaking.UNVERIFIED_CAP`) |
| Japanese letter invents a relationship ("先日はお世話になりました") | `japanese_checks.check_letter` — hard fail: QA fails and approval is refused |
| Letter has casual endings, leftover English, missing 敬具, unconfirmed prices | Same module — warnings shown on the proposal screen |
| "Verified" without proof slips through | QA rejects it; DB constraint `verified_needs_source` |
| Simulated reactions presented as real | `SimulatedObjection.label` is a fixed literal string |
| Draft email sent with gaps | `【要確認：…】` placeholders block approval (API returns 422) |
| Platform sends email | There is no sending code. Approval only changes a status |

## 4. Scoring model

```
S = 0.25·P + 0.20·C + 0.20·M + 0.15·D + 0.10·R + 0.10·E
```

| Factor | Meaning | Set by |
|---|---|---|
| P | Product-category fit | model, with rationale |
| C | Channel compatibility | model, with rationale |
| M | Market-positioning compatibility | model, with rationale |
| D | Distribution capability | model, with rationale |
| R | Regional / commercial relevance | model, with rationale |
| E | Evidence quality | **code**: verified = 1, inferred = 0.4, unknown = 0.1, rejected = −0.5; capped at 60 if fewer than 3 verified claims |

Tiers: **high** ≥ 80 · **medium** 65–79 · **review** < 65.
**Learning loop:** real outcomes adjust the score: positive +15, neutral +3, no reply −5, negative −25 (bounded 0–100).
The score is an internal prioritisation model, **not** a probability of purchase — the UI says so.

## 5. Fireworks: inference vs. Nexus

- **Fireworks inference** (`integrations/fireworks.py`) is the product's runtime: OpenAI-compatible
  Chat Completions with `response_format: {"type": "json_schema", ...}`. The schema is also described in the
  prompt, as Fireworks' docs recommend. Retries with back-off; outputs validated by Pydantic.
- **Fireworks Nexus** is the team's **coding-agent infrastructure** (Claude Code routed through Nexus) used to
  build this repository. Inference calls are never reported as Nexus usage. See [ADR-0002](adr/0002-nexus-vs-inference.md).

Model choice is configuration (`FIREWORKS_MODEL`, `FIREWORKS_MODEL_LOCALIZATION`), so the team can compare
models for Japanese quality on day 4 without code changes.

## 6. Data model

Implemented in `database/migrations/001_init.sql`:

| Entity | Key fields | Notes |
|---|---|---|
| `companies` | name, country, sector, profile, owner_id | RLS: owner only |
| `products` | description, category, certifications, price, shelf life | |
| `prospects` | name, url, channel_type, location, discovery_source_url | check: real ⇒ source required |
| `evidence` | claim, status, source_url, excerpt, retrieved_at | check: verified ⇒ URL + excerpt |
| `matches` | P C M D R E scores, score, tier, rationale | |
| `outreach` | subject_ja, body_ja, status, approved_by | check: non-draft ⇒ approver recorded |
| `buyer_responses` | outcome, notes | feeds the learning loop |
| `source_chunks` | chunk, `vector(768)` embedding | pgvector + HNSW index, for retrieval |
| `documents` | id, kind, jsonb body | what the API writes today (fast path) |

The MVP API stores whole runs as JSON documents (local file or Supabase `documents` table). The relational
tables are the target model for reporting and multi-user use; migrating to them is ticket **BE-12** (post-MVP).

## 7. API

| Method | Path | Purpose |
|---|---|---|
| GET | `/health` | mode, storage, model |
| POST | `/projects` | create a company profile |
| POST | `/projects/{id}/runs` | start the workflow (`?wait=true/false`; default waits in mock, runs in background in live) |
| GET | `/projects/{id}/runs` | all runs of a project, newest first |
| GET | `/runs/{id}` | everything a run produced (poll this while `status` is `running`) |
| GET | `/runs/{id}/ranking` | ranking adjusted by real buyer outcomes |
| GET | `/runs/{id}/report.md` | exportable intelligence report |
| POST | `/proposals/{id}/approve` | human approval (blocked while placeholders remain) |
| POST | `/proposals/{id}/response` | record a real buyer response |
| POST | `/demo` | one-click illustrative demo |

Interactive docs: `http://localhost:8000/docs`. Write endpoints can be protected with `API_KEY`
(header `X-API-Key`).

## 8. Security and privacy

- Secrets only in `.env` (git-ignored); `.env.example` documents every variable.
- Supabase service key is used **server-side only**; RLS enabled on every table.
- The fetcher identifies itself (`HTTP_USER_AGENT`), respects `robots.txt` (read once per host), decodes
  Shift_JIS pages correctly, and reads at most 3 pages / 30k characters per company.
- Only short excerpts (≤ 300 characters) of public pages are stored, for verification.
- No personal contact data is scraped or stored by the MVP; contact persons are a human task.
- Confidential producer data (prices, volumes) stays in the producer's project and is not sent to search providers.

## 9. Deployment

Step-by-step guide: [DEPLOYMENT.md](DEPLOYMENT.md).

| Part | Recommended host | Notes |
|---|---|---|
| Web | Vercel | set `NEXT_PUBLIC_API_URL`; works offline with bundled demo data |
| API | Render (`render.yaml` blueprint) — or Railway / Fly.io / Cloud Run with `Dockerfile.api` | non-root container, health check, honours `$PORT` |
| DB | Supabase | run the migration; set `STORAGE_BACKEND=supabase` |

The web app falls back to bundled demo data if the API is unreachable, so the public demo URL never shows a
blank page during judging.
