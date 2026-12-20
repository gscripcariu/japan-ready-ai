# Japan-Ready OS v2 — Architecture

**A market-entry operating system for European food producers entering Japan.**
A team of specialised AI agents does the research, analysis and drafting a Japan-market consultant would do —
with every fact traceable to its source, and a human approving everything that leaves the building.

## 1. The big picture

```mermaid
flowchart LR
  subgraph Browser["Web app (Next.js, static)"]
    UI[Workspace: Overview · Agents · Products · Buyers · Proposals · Follow-up · Copilot · Report]
  end
  subgraph Server["API (FastAPI) — /api"]
    API[REST endpoints] --> ENG[Durable task-graph engine]
    API --> COP[Copilot: retrieval + cited answers]
    API --> PRC[Pricing calculator]
  end
  subgraph Agents["14 specialist agent handlers"]
    A1[Intake] --> A2[Product Analyst]
    A2 --> A3[Regulatory Navigator] & A4[Market Intelligence] & A5[Pricing Strategist] & A6[Spec-Sheet Writer]
    A2 --> A7[Buyer Discovery] --> A8[Buyer Intelligence ×N] --> A9[Fit Scoring ×N] --> A10[Shortlist Strategist]
    A10 --> A11[Japanese Proposal Writer ×3] --> A12[Follow-up Planner] --> A13[Evidence Auditor] --> A14[Report Writer]
  end
  UI <--> API
  ENG --> Agents
  Agents --> FW[(Fireworks inference · JSON schema)]
  Agents --> WEB[(Company websites · search · curated seed list)]
  Agents --> KB[(Curated regulatory knowledge base)]
  ENG <--> DB[(Supabase Postgres: projects · jobs · tasks · artifacts · events)]
```

## 2. Why a durable task graph

Each analysis (**job**) is a graph of **tasks**. Tasks are stored in the database, claimed atomically with a
time-limited lease, executed in parallel, retried on failure, and may create new tasks (one research task per
prospect, one proposal per shortlisted buyer). Because state lives in the database, not in memory:

- a job **survives restarts** and serverless time limits — any worker (a background thread, or the browser calling
  `POST /jobs/{id}/tick`) can continue it;
- two workers can never run the same task (atomic claim);
- a crashed worker's task is reclaimed when its lease expires;
- the UI shows the team at work in real time from the **event log**.

## 3. The agents

| Agent | Produces | Grounding |
|---|---|---|
| Intake | Company + product profile from the producer's website | Multi-page fetch of the producer's own site |
| Product Analyst | Japan-readiness, gaps, positioning | Producer data |
| Regulatory Navigator | Checklist per product (blockers / important / check) | **Curated knowledge base** with official Japanese sources; the model may only select and prioritise |
| Market Intelligence | Sector evidence with sources | Search results; quotes verified in code |
| Pricing Strategist | EXW → duty-paid landed cost → shelf price in yen | Deterministic arithmetic, assumptions listed |
| Spec-Sheet Writer | 商品規格書 draft | Only provided data; everything else 要確認 |
| Buyer Discovery | Candidate buyers | Real search results or the founder's curated list only |
| Buyer Intelligence | Dossier per buyer | Multi-page site reading; **excerpt verification in code** |
| Fit Scoring | Transparent weighted score | Evidence quality computed in code; unverified prospects capped |
| Shortlist Strategist | Top prospects | Scores |
| Japanese Proposal Writer | Formal first-contact letter + back-translation + rehearsal objections | Verified facts only; 【要確認】 placeholders; letter checks |
| Follow-up Planner | Business-day cadence | Japanese B2B norms |
| Evidence Auditor | QA report + next actions | Deterministic rules, no model |
| Report Writer | Intelligence report | All artifacts |
| **Copilot** (on demand) | Answers with citations | Retrieval over the job's own artifacts; citations validated |

## 4. Trust architecture (unchanged principles, stronger enforcement)

1. Nothing is invented — companies come from sources, facts from quoted excerpts verified on fetched pages.
2. Three labels everywhere: **Verified · AI inference · Needs verification**.
3. Regulation is orientation, not advice — every item links to an official source and needs human confirmation.
4. Prices are labelled estimates with visible assumptions.
5. Humans approve; the platform never sends a message.
6. Simulation is never validation.

## 5. Deployment

One Vercel project serves the static web app and the Python API at `/api` (`vercel.json`), with Supabase as the
durable store. On serverless hosting the browser drives the engine with short `tick` calls; on a container host a
background thread does. Both use the same engine and the same database.
