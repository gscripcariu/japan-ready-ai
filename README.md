# Japan-Ready OS

**A market-entry operating system for European food producers entering Japan.**
Give it a producer's website, or describe the products, and a team of 14 specialised AI agents does the work a
Japan-market consultant would do:

| | |
|---|---|
| **Intake** | reads the producer's website and builds the company and product profile |
| **Product intelligence** | Japan-readiness per product, gaps, positioning |
| **Regulatory Navigator** | import and labelling checklist per product, every item linked to an official Japanese source |
| **Market Intelligence** | sector evidence, with sources |
| **Pricing Strategist** | EXW → duty-paid landed cost → estimated Tokyo shelf price in yen, all assumptions visible |
| **Spec-Sheet Writer** | 商品規格書 draft — the product specification sheet importers ask for |
| **Buyer Discovery & Intelligence** | real Japanese buyers only, researched page by page, every fact verified in code |
| **Fit Scoring & Shortlist** | transparent weighted score, learns from real buyer replies |
| **Japanese Proposal Writer** | formal first-contact letter, back-translation, automatic letter checks, rehearsal objections |
| **Follow-up Planner** | business-day cadence per buyer |
| **Evidence Auditor & Report Writer** | deterministic QA, next actions, exportable report |
| **Copilot** | ask anything about the project; answers cite the project's own evidence |

A durable task-graph engine runs the agents in parallel, survives restarts, and works on serverless hosting.
A human approves everything; nothing is ever sent by the platform.

> **Trust by design:** the model cannot verify itself. A claim is *Verified* only when code finds its quoted
> excerpt on the fetched page. Everything else is labelled *AI inference* or *Needs verification*.

Architecture: [docs/v2/ARCHITECTURE.md](docs/v2/ARCHITECTURE.md) · Build contracts: [docs/v2/CONTRACTS.md](docs/v2/CONTRACTS.md)

## Try it in 5 minutes (no API keys needed)

The project has a **mock mode**: it runs the whole workflow offline with clearly-labelled illustrative data.
Perfect for a first look, for UI work, and for tests.

### What you need installed

| Tool | Why | Check with |
|---|---|---|
| Python 3.11 or newer | runs the AI agents and the API | `python3 --version` |
| Node.js 20 or newer | runs the web interface | `node --version` |
| Git | downloads and versions the code | `git --version` |

On Windows, use **WSL Ubuntu** (the same terminal you use for Claude Code).

### Step by step

```bash
# 1. Go into the project folder
cd japan-ready-ai

# 2. Create a private Python environment (keeps packages tidy)
python3 -m venv .venv
source .venv/bin/activate           # on Windows WSL this is the same command

# 3. Install everything
pip install -r requirements-dev.txt
cd apps/web && npm install && cd ../..

# 4. Create your settings file from the template
cp .env.example .env                 # mock mode is already switched on
cp apps/web/.env.local.example apps/web/.env.local

# 5. Start the API (leave this terminal open)
uvicorn apps.api.main:app --reload --port 8000

# 6. In a SECOND terminal, start the web app
cd apps/web && npm run dev
```

Now open **http://localhost:3000** → click **New company** → **Run the illustrative demo**.
The interactive API documentation is at **http://localhost:8000/docs**.

> Shortcut: if you have `make`, type `make help` to see every command (`make install`, `make api`, `make web`, `make test`).
> Or run everything with Docker: `docker compose up --build`.

### Check that everything works

```bash
make test     # all automated tests — should all pass (includes simulated live runs)
make eval     # runs 5 test company profiles through the full workflow
```

---

## Switch to live mode (real AI, real companies)

Edit `.env`:

```bash
JRA_MODE=live
FIREWORKS_API_KEY=fw_...              # from your Fireworks account
FIREWORKS_MODEL=accounts/fireworks/models/<a model that supports JSON-schema output>
SEARCH_PROVIDER=seed                  # safest for the demo (see below)
```

**Where do the Japanese prospects come from?** Never from the AI's imagination. Two options:

- `SEARCH_PROVIDER=seed` — you (the Japan expert) list companies you have checked in
  `data/seeds/prospects.json`. The agents research their public websites and build verified dossiers.
  **Recommended for the competition demo.**
- `SEARCH_PROVIDER=tavily | brave | serper` + `SEARCH_API_KEY` — live web search. The discovery agent may only
  choose among real search results; anything else is discarded in code.

Restart the API after changing `.env`.

**Useful tools for live mode:**

```bash
python scripts/validate_seeds.py                       # check your curated prospect list (and that each site answers)
python scripts/compare_localization_models.py   --models accounts/fireworks/models/<model-a> accounts/fireworks/models/<model-b>   # rate Japanese drafts side by side
python scripts/export_demo_workspace.py                      # refresh the offline demo the web app falls back to
```

---

## How the project is organised

```text
japan-ready-ai/
├── apps/
│   ├── api/                 FastAPI backend: HTTP endpoints (main.py) + services
│   └── web/                 Next.js + TypeScript + Tailwind interface (5 screens)
├── agents/                  One file per agent + the orchestrator that runs them in order
├── core/                    Shared contracts (schemas), scoring formula, storage, report export
├── integrations/            Fireworks inference client, web search, page fetching & verification
├── database/migrations/     Supabase/PostgreSQL schema with pgvector and row-level security
├── evaluations/             5 test profiles + an evaluation harness
├── tests/                   Automated tests (including the anti-hallucination guarantees)
├── data/seeds/              Human-curated prospect list (empty on purpose)
├── docs/                    Product brief, architecture, plan, demo script, decisions (ADRs)
└── CLAUDE.md                Working instructions for Claude Code (via Fireworks Nexus)
```

## The documentation

| Read this | If you want to know |
|---|---|
| [docs/PRODUCT_BRIEF.md](docs/PRODUCT_BRIEF.md) | The problem, the customer, the MVP scope, user stories |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | How the system works, agent by agent |
| [docs/EVIDENCE_POLICY.md](docs/EVIDENCE_POLICY.md) | The trust rules and where the code enforces them |
| [docs/EXECUTION_PLAN.md](docs/EXECUTION_PLAN.md) | The 7-day plan with tickets, owners and deadlines |
| [docs/TEAM.md](docs/TEAM.md) | Roles, responsibilities, recruitment, Nexus evidence |
| [docs/DEMO_SCRIPT.md](docs/DEMO_SCRIPT.md) | The 3-minute judged demonstration, second by second |
| [docs/SUBMISSION_CHECKLIST.md](docs/SUBMISSION_CHECKLIST.md) | Everything to tick before the deadline |
| [docs/SUBMISSION_DAY.md](docs/SUBMISSION_DAY.md) | Hour-by-hour plan for Sunday 20 December |
| [docs/PROJECT_OVERVIEW.md](docs/PROJECT_OVERVIEW.md) | Ready-to-paste text for the submission form |
| [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) | Click-by-click: Supabase + Render + Vercel |
| [docs/QUALITY_SCORECARD.md](docs/QUALITY_SCORECARD.md) | How the project was reviewed and improved, area by area |
| [docs/COMMERCIAL_STRATEGY.md](docs/COMMERCIAL_STRATEGY.md) | How this becomes a business after the Buildathon |
| [docs/SETUP_NEXUS.md](docs/SETUP_NEXUS.md) | How each teammate connects Claude Code through Fireworks Nexus |
| [docs/CLAUDE_CODE_PROMPTS.md](docs/CLAUDE_CODE_PROMPTS.md) | Copy-ready prompts for each development ticket |
| [docs/adr/](docs/adr/) | Why we made the key technical decisions |

## Licence

MIT — see [LICENSE](LICENSE). Change it before publishing if the founders decide otherwise.
