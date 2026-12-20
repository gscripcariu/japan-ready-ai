# Project Overview — for the submission form

*Copy the sections you need. Replace the bracketed items before submitting.*

## One-liner

**Japan-Ready AI** tells a European food producer whom to approach in Japan, why they might buy, and what to say —
with an evidence trail behind every claim.

## Problem

Romanian SMEs with excellent products rarely reach Japan. Finding the right importer takes months of desk research
or a consultant's report; language and business etiquette stop most first contacts; nobody can test buyer interest
before spending on certification and trade fairs.

## Solution

A multi-agent business-development platform. Seven specialised agents, running on Fireworks inference:

1. **Product Analyst** — Japan-readiness score, gaps, regulatory topics to verify
2. **Market Researcher** — sector evidence with sources
3. **Buyer Discovery** — candidates only from real search results or a human-curated list
4. **Buyer Intelligence** — reads each prospect's company pages (会社概要, 事業内容, 取扱商品)
5. **Matchmaking** — transparent weighted score with written rationale
6. **Japanese Localization** — formal first-contact letter + back-translation + cultural notes
7. **Quality Assurance** — deterministic checks on every claim and every letter

A human approves everything; the platform never sends a message. Real buyer replies feed a learning loop that
re-ranks prospects.

## What makes it different: the evidence trail

The model cannot verify itself. A claim becomes **Verified** only when code finds the model's quoted excerpt on the
fetched page — and records which page. Everything else is labelled *AI inference* or *Needs verification*. Prospects
with no verified facts are capped in code; invented relationships in a Japanese letter block approval; the database
enforces the same rules with constraints.

## Who pays

Romanian (later, Central & Eastern European) premium-food producers — honey, cheese, preserves, wine, organic
products. Offer ladder: Intelligence Report €490 → Market Validation €1,490 → Market Development €3,000–5,000+,
combining the platform with human Japan-market expertise. (Prices are experiments, not yet validated.)

## Technology

Python · FastAPI · Pydantic (JSON-schema contracts for every agent) · Fireworks inference with
`response_format: json_schema` · Next.js + TypeScript + Tailwind · Supabase Postgres + pgvector with row-level
security · Docker · GitHub Actions. 39 automated tests, including a simulated live run (mocked Fireworks and
websites) that proves the anti-hallucination guarantees end to end.

## Built with Fireworks Nexus

Every teammate built with Claude Code routed through their own Nexus account. Favourite feature:
**[George to fill in, in his own words — the video asks for this]**.

## Team

- **George V. Scripcariu** — founder; product, Japan-market expertise and Japanese validation (30+ years in
  international business development, executive trainer in Tokyo since 1999)
- **[Name]** — [role]
- **[Name]** — [role]

## Links

- Demo: **[Vercel address]**
- Repository: **[GitHub address]**
- Video: **[video link]**

## What is real in the demo

[State honestly: e.g. "Live run for [producer], with permission; N Japanese prospects from a list curated by the
founder; all sources clickable." — or, if not live: "Illustrative mock data, clearly labelled."]
