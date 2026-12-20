# ADR-0002 — Nexus is how we build; Fireworks inference is how the product runs

**Status:** Accepted · 14 Dec 2026

**Context.** The Buildathon requires meaningful use of Fireworks Nexus. The product also calls Fireworks models.
Confusing the two would misreport our Nexus usage.

**Decision.** Fireworks **Nexus** is the team's coding-agent infrastructure (Claude Code routed through Nexus),
used under each teammate's own account. The product's runtime calls go to the **Fireworks inference API**
(`integrations/fireworks.py`). We never claim application inference calls as Nexus usage.

**Consequences.** Nexus evidence is collected per person (TEAM.md). Inference model choice is configuration.
