# ADR-0004 — A first-class, clearly labelled mock mode

**Status:** Accepted · 14 Dec 2026

**Context.** Four people must work in parallel from day 1; judges may try the app without keys; tests must be free and fast.

**Decision.** `JRA_MODE=mock` runs the whole workflow offline with deterministic, **illustrative** data:
prospects are named "Illustrative Prospect A…E", have no websites, use the reserved `example.org` domain for sources,
and every screen and report shows an "Illustrative demo data" banner. The web app bundles one mock run so a public URL
never shows a blank page.

**Consequences.** + Parallel work, free CI, robust demo. − Mock output must never be mistaken for research — hence the labels.
