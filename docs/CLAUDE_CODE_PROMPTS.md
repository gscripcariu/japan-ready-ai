# Copy-ready prompts for Claude Code (via Nexus)

Paste one prompt per session. Claude Code reads `CLAUDE.md` automatically.

## D1-3 · Live Product Analyst
> Ticket D1-3. Switch to live mode with my Fireworks key in `.env`. Run `ProductAnalyst` on the product in
> `core/demo.py` (I will replace it with the real producer). If the model's JSON fails validation, improve the
> system prompt in `agents/product_analyst.py` — do not loosen the schema. Add a test that a sample live response
> (saved as a fixture) validates. Report the 3 runs' outputs.

## D2-1 · Buyer Intelligence on the seed list
> Ticket D2-1. With `SEARCH_PROVIDER=seed`, run the pipeline on `data/seeds/prospects.json`. For each dossier print
> verified / unknown counts. Where an excerpt fails verification, show me the claim, the excerpt and the closest
> matching page text so we can improve the prompt. Never mark anything verified outside `verify_excerpt`.

## Already implemented (no prompt needed)
D2-2 multi-page fetching · D2-4 live progress · D3-2 comparison script · D4-2 report export · D4-3 learning-loop view.

## D2-2b · Inspect verification misses
> Run the pipeline in live mode on the seed list. For every claim that ended as "unknown" because its excerpt was
> not found, print the claim, the excerpt and the most similar sentence from the fetched pages, so we can tune the
> Buyer Intelligence prompt to quote verbatim. Do not relax `verify_excerpt`.

## (archived) D2-2 · Multi-page fetching for Japanese sites
> Ticket D2-2. Extend `SourceFetcher` so Buyer Intelligence can fetch up to 3 pages per site: the given URL plus
> links whose path or text matches 会社概要, 事業内容, 取扱商品, company, about, products. Respect robots.txt,
> keep total text under 30k chars, and record which page each verified excerpt came from. Add tests with
> `httpx.MockTransport`.

## D2-4 · Live progress in the UI
> Ticket D2-4. Make `POST /projects/{id}/runs` start the run in a FastAPI BackgroundTask and return immediately with
> status "running"; the orchestrator already saves after each step. In the web dashboard, poll `/runs/{id}` every
> 2 s while status is running and animate the agent trace. Keep mock mode synchronous-fast. Update tests.

## D3-2 · Model comparison for Japanese
> Ticket D3-2. Write `scripts/compare_localization_models.py` that runs the Localization agent for the top-3
> prospects with each model in a list, and writes a Markdown file with the drafts side by side plus an empty 1–5
> rating column for the founder.

## D4-4 · Deployment
> Ticket D4-4. Prepare deployment: Render (or Railway) for `Dockerfile.api` with env vars documented, Vercel for
> `apps/web` with `NEXT_PUBLIC_API_URL`. Add a `docs/DEPLOYMENT.md` with click-by-click steps for a beginner.
