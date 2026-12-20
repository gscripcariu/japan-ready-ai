# Contributing

1. Pick a ticket from `docs/EXECUTION_PLAN.md` and say so in Discord.
2. Branch: `git checkout -b <ticket-id>-short-name`.
3. Work with Claude Code through **your own** Nexus account (save evidence — see docs/TEAM.md).
4. Before pushing: `make test` and `ruff check .` must pass; mock mode must still work.
5. Open a pull request with: what changed, how you tested it, screenshots for UI changes. One review, then merge.
