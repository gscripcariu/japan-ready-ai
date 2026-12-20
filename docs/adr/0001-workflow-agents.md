# ADR-0001 — Agents as typed workflow steps, not autonomous services

**Status:** Accepted · 14 Dec 2026

**Context.** The brief calls for six specialist capabilities plus an orchestrator. Running them as
independent, continuously-running autonomous agents adds infrastructure, non-determinism and failure modes
we cannot debug in seven days.

**Decision.** Each agent is a Python class with a typed input and a Pydantic output. A Lead Orchestrator
calls them in a fixed order and logs each step (agent, status, duration, detail).

**Consequences.** + Predictable, testable, demo-able (the agent trace is visible). + Mock mode for free.
− Less "autonomy" theatre; parallelism (e.g. dossiers) is a later optimisation (`asyncio.gather`).
