# Execution Plan — 7 days to submission

**Hard deadline: Monday 21 December 2026, 07:59 UTC = 09:59 Bucharest (EET, UTC+2).**
Internal deadline: **Sunday 20 December, 20:00 Bucharest** — submission fully uploaded. The last 14 hours are buffer.
Confirm the cutoff on the official event page on day 1; if it differs, the event page wins.

> **Update, 20 December:** tickets D2-2 (multi-page fetching), D2-4 (live progress), D4-2 (report export),
> D4-3 (learning-loop view) and the tooling for D3-2 (model comparison) are now implemented and tested.
> For today, follow [SUBMISSION_DAY.md](SUBMISSION_DAY.md).
>
> **Head start:** this repository already contains a working vertical slice (all 7 agents in mock mode,
> API, 5 screens, tests, evaluation harness, DB schema). The week is about **going live with real data,
> Japanese quality, deployment and the demo** — not about scaffolding.

## Ground rules

1. **Vertical slice first** — one product, one real producer, end to end, before anything wider.
2. **Main branch always runs.** Small pull requests; `make test` must pass before merging.
3. **No new major features after Saturday 19 December.** Stabilise and rehearse.
4. **Every teammate uses their own registered Nexus account** for coding work and saves evidence daily.
5. **Daily rhythm (Bucharest time):** 10:00 stand-up (15 min) · 18:00 demo of the day's work (15 min).

## Owners

| Code | Person | Role |
|---|---|---|
| **GS** | George (founder) | Product, Japan expertise, Japanese validation, demo & pitch |
| **AI** | AI engineer | Fireworks integration, prompts, agent quality, evaluation |
| **FS** | Full-stack developer | Web app, API, Supabase, deployment |
| **DR** | Data / research engineer | Search, fetching, prospect data, provenance, tests |

If the team is smaller, GS + one engineer can deliver the plan by dropping tickets marked *(stretch)*.

## Day-by-day plan

### Mon 14 Dec (tonight) — Foundation
| ID | Ticket | Owner | Done when |
|---|---|---|---|
| D0-1 | Post recruitment message in Discord `#introduce-yourself` (see TEAM.md) | GS | posted |
| D0-2 | Create the GitHub repo `japan-ready-ai`, push this code (private until submission) | GS | repo exists, CI green |
| D0-3 | Install Fireworks Nexus in WSL, connect Claude Code, verify with the Buildathon e-mail | GS | first Nexus-assisted commit |
| D0-4 | Run `make install && make test && make eval` locally | GS | 17 tests pass, 5/5 profiles pass |
| D0-5 | Ask one real Romanian producer for permission to be the demo case | GS | written yes (or decision to use the illustrative company) |

### Tue 15 Dec — Team, data and live inference
| ID | Ticket | Owner | Done when |
|---|---|---|---|
| D1-1 | Confirm team, registrations, roles, repo access, working agreement | GS | every member approved on the event platform |
| D1-2 | Every member installs Nexus + Claude Code, makes one commit through it | ALL | evidence saved in `nexus-evidence/` |
| D1-3 | Live mode: Fireworks key in `.env`; run Product Analyst on the real product; fix schema errors | AI | live run of step 1 succeeds 3/3 times |
| D1-4 | Curate 15–20 Japanese prospects in `data/seeds/prospects.json` (company site URL, channel, why) | GS + DR | list reviewed by GS |
| D1-5 | Supabase project; apply `001_init.sql`; `STORAGE_BACKEND=supabase` works | FS | run saved and reloaded from Supabase |

### Wed 16 Dec — Intelligence engine
| ID | Ticket | Owner | Done when |
|---|---|---|---|
| D2-1 | Buyer Intelligence live on the seed list: fetch, extract, verify excerpts | DR + AI | ≥ 10 dossiers, ≥ 70 % claims Verified |
| D2-2 | Handle Japanese sites: encoding, `/company` & `/about` sub-pages (fetch 2–3 pages per site) | DR | verified share improves vs. D2-1 |
| D2-3 | Search provider (Tavily/Brave/Serper) behind a flag; compare against the seed list | DR | report: how many seed companies search also finds *(stretch)* |
| D2-4 | Live progress in the UI: poll the run while it executes | FS | dashboard updates step by step |

### Thu 17 Dec — Matching and Japanese
| ID | Ticket | Owner | Done when |
|---|---|---|---|
| D3-1 | Matchmaking live; GS reviews the top-10 ranking and notes disagreements | AI + GS | GS agrees with the top 3 |
| D3-2 | Compare 2–3 Fireworks models for Japanese proposals; pick one for `FIREWORKS_MODEL_LOCALIZATION` | AI + GS | GS rates each draft 1–5; winner chosen |
| D3-3 | Prompt tuning: keigo level, length, seasonal greeting, modest ask | GS + AI | 3 drafts rated ≥ 4/5 by GS |
| D3-4 | QA in live mode: 0 rejected claims on the demo run | AI | QA overall = pass or pass_with_flags |

### Fri 18 Dec — Complete user experience
| ID | Ticket | Owner | Done when |
|---|---|---|---|
| D4-1 | Polish 5 screens; empty, loading and error states; mobile check | FS | GS signs off visually |
| D4-2 | Report export button + nicely formatted report | FS | report opens and reads well |
| D4-3 | Learning-loop demo: approve a proposal, record a response, show re-ranking | FS | works on the deployed app |
| D4-4 | Deploy API + web publicly (Render/Railway + Vercel), set `API_KEY` | FS | public URL works from a phone |

### Sat 19 Dec — Quality (feature freeze at 23:59)
| ID | Ticket | Owner | Done when |
|---|---|---|---|
| D5-1 | `make eval` in live mode on all 5 profiles + the real case; fix failures | AI + DR | all automatic checks pass |
| D5-2 | Human checklist for every case (EVIDENCE_POLICY, evaluation harness) | GS | checklist complete |
| D5-3 | Verify every source link on the demo run by hand | GS | 100 % checked |
| D5-4 | README, ARCHITECTURE and screenshots updated | FS + AI | docs match the product |

### Sun 20 Dec — Submission
| ID | Ticket | Owner | Done when |
|---|---|---|---|
| D6-1 | Rehearse the 3-minute demo 3 times (DEMO_SCRIPT.md) | GS | under 3:00 |
| D6-2 | Record the video (backup: pre-recorded run in case live is slow) | GS + FS | video uploaded |
| D6-3 | Collect Nexus evidence from every teammate | ALL | folder complete |
| D6-4 | Make the repo public; final secret scan (`git log -p | grep -i key`) | FS | no secrets |
| D6-5 | Submit: overview, team, repo, demo URL, video — **by 20:00 Bucharest** | GS | confirmation received |

## Risk register

| Risk | Trigger | Response |
|---|---|---|
| Live search finds few importers | D2-3 shows < 5 relevant | Use the curated seed list for the demo; say so honestly |
| A model's Japanese is stiff | D3-2 ratings < 4 | Try another model; strengthen the template; GS edits |
| Live run too slow on stage | > 90 s | Show a completed live run, then trigger a new one in the background |
| Deployment breaks | any time after D4-4 | Web falls back to bundled demo data; keep last good deploy |
| Teammate drops out | missed two stand-ups | Re-assign; stretch tickets dropped first |
