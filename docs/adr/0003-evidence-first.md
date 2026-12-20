# ADR-0003 — Verification is done by code, not by the model

**Status:** Accepted · 14 Dec 2026

**Context.** The product's credibility depends on never presenting invented facts. Asking a model whether its own
claims are true is circular.

**Decision.** (1) Discovery may only select among real search results / a curated list — enforced in code.
(2) A claim becomes *Verified* only if its quoted excerpt is literally present in the fetched page (NFKC-normalised).
(3) QA is deterministic. (4) Evidence quality and the final score are computed in code.
(5) The database enforces the same invariants with CHECK constraints.

**Consequences.** + Defensible "evidence trail". − Some true facts stay "Needs verification" when the model
paraphrases instead of quoting; prompts ask for exact excerpts, and the founder reviews the rest.
