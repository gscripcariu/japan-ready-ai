# Instructions for Claude Code (used through Fireworks Nexus)

You are working on **Japan-Ready AI**, an evidence-first multi-agent platform that helps Romanian premium-food
producers find Japanese buyers. Read `docs/PRODUCT_BRIEF.md` and `docs/ARCHITECTURE.md` before larger changes.

## Non-negotiable product rules
- Never write code or prompts that invent companies, contacts, e-mails, buying interest or relationships.
- Keep the three evidence labels (verified / inferred / unknown) intact end to end.
- A claim is only *verified* by code (`integrations/sources.verify_excerpt`), never by a model.
- The platform never sends messages. Approval only changes a status.
- Simulated buyer reactions keep their fixed label.

## Engineering rules
- Every agent returns a Pydantic model from `core/schemas.py`. Add fields there first.
- Every new behaviour gets a test in `tests/`. Run `make test` and `ruff check .` before finishing.
- Mock mode must keep working offline (`JRA_MODE=mock`). New agents need a `_mock` path.
- Do not put secrets in code. New settings go in `core/config.py` **and** `.env.example`.
- Keep the web types in `apps/web/lib/types.ts` in sync with `core/schemas.py`.
- Small, focused changes; reference the ticket ID from `docs/EXECUTION_PLAN.md` in commit messages.

## Useful commands
make test · make eval · make api · make web · python scripts/export_demo_workspace.py
