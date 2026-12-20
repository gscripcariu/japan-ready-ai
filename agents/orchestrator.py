"""Lead Orchestrator — runs the end-to-end commercial workflow.

    onboarding → product intelligence → market research → buyer discovery
    → buyer intelligence → matchmaking → Japanese proposals (+ simulation)
    → quality assurance → next actions

Design choices (see docs/ARCHITECTURE.md):
  * Each step is logged with timing so the UI can show the agent trace live.
  * Per-prospect work (research, scoring, proposals) runs in parallel AND in isolation:
    one unreachable website or one malformed model answer degrades that prospect only,
    it never sinks the whole run. Failures are visible in the step log and the dossier.
  * Core steps (product, discovery) are fatal: without them there is nothing honest to show.
"""
from __future__ import annotations

import logging
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from typing import TypeVar

from agents.base import AgentContext
from agents.buyer_discovery import BuyerDiscovery
from agents.buyer_intelligence import BuyerIntelligence, unreachable_dossier
from agents.buyer_simulation import BuyerSimulation
from agents.localization import Localization
from agents.market_researcher import MarketResearcher
from agents.matchmaking import Matchmaking
from agents.product_analyst import ProductAnalyst
from agents.quality_assurance import QualityAssurance
from core.schemas import NextAction, PipelineRun, Project, StepLog

log = logging.getLogger(__name__)
TOP_PROPOSALS = 3
T = TypeVar("T")
R = TypeVar("R")


class Orchestrator:
    def __init__(self, ctx: AgentContext | None = None, on_step: Callable[[PipelineRun], None] | None = None,
                 max_workers: int = 4):
        self.ctx = ctx or AgentContext()
        self.on_step = on_step or (lambda run: None)
        self.max_workers = max_workers

    # ------------------------------------------------------------------ helpers
    def _step(self, run: PipelineRun, agent: str, fn: Callable[[], T], detail: Callable[[T], str]) -> T:
        started = datetime.now(UTC)
        t0 = time.perf_counter()
        try:
            result = fn()
        except Exception as err:
            run.steps.append(StepLog(agent=agent, status="error", started_at=started,
                                     duration_ms=int((time.perf_counter() - t0) * 1000), detail=str(err)[:500]))
            self._sync(run)
            raise
        run.steps.append(StepLog(agent=agent, status="ok", started_at=started,
                                 duration_ms=int((time.perf_counter() - t0) * 1000), detail=detail(result)))
        self._sync(run)
        return result

    def _parallel(self, items: list[T], work: Callable[[T], R], fallback: Callable[[T, Exception], R | None],
                  failures: list[str]) -> list[R]:
        """Run `work` on every item concurrently; a failing item uses `fallback` (or is dropped if None)."""
        def safe(item: T) -> R | None:
            try:
                return work(item)
            except Exception as err:  # noqa: BLE001 — isolate one item's failure
                log.warning("Item failed in parallel step: %s", err)
                failures.append(str(err)[:200])
                return fallback(item, err)

        with ThreadPoolExecutor(max_workers=self.max_workers) as pool:
            results = list(pool.map(safe, items))
        return [r for r in results if r is not None]

    def _sync(self, run: PipelineRun) -> None:
        run.telemetry = list(self.ctx.llm.calls)
        self.on_step(run)

    # ------------------------------------------------------------------ workflow
    def run(self, project: Project, run: PipelineRun | None = None) -> PipelineRun:
        run = run or PipelineRun(project_id=project.id, mode=self.ctx.settings.effective_mode)
        company = project.company
        product = company.products[0]  # MVP: one product per run (see docs/PRODUCT_BRIEF.md)
        try:
            intel = self._step(run, "product_analyst",
                               lambda: ProductAnalyst(self.ctx).run(company, product),
                               lambda r: f"Readiness {r.readiness_score}/100, {len(r.regulatory_flags)} regulatory flags")
            run.product_intelligence = [intel]

            run.market_evidence = self._step(run, "market_researcher",
                                             lambda: MarketResearcher(self.ctx).run(product.category, intel),
                                             lambda r: f"{len(r.observations)} observations")

            run.candidates = self._step(run, "buyer_discovery",
                                        lambda: BuyerDiscovery(self.ctx).run(product.category, intel),
                                        lambda r: f"{len(r)} candidates ({sum(c.is_illustrative for c in r)} illustrative)")
            if not run.candidates:
                raise RuntimeError("No prospects found. Add curated prospects to data/seeds/prospects.json "
                                   "or configure SEARCH_PROVIDER.")

            bi = BuyerIntelligence(self.ctx)
            to_research = run.candidates[: self.ctx.settings.max_dossiers]
            bi_fail: list[str] = []
            run.dossiers = self._step(
                run, "buyer_intelligence",
                lambda: self._parallel(to_research, lambda c: bi.run(c, intel),
                                       lambda c, e: unreachable_dossier(c, f"research error: {e}", bi.name), bi_fail),
                lambda r: f"{len(r)} dossiers, {sum(len(d.evidence) for d in r)} claims"
                          + (f", {len(bi_fail)} research failure(s)" if bi_fail else ""))

            mm = Matchmaking(self.ctx)
            mm_fail: list[str] = []
            matches = self._step(
                run, "matchmaking",
                lambda: self._parallel(run.dossiers, lambda d: mm.run(intel, d), lambda d, e: None, mm_fail),
                lambda r: f"{len(r)} prospects scored" + (f", {len(mm_fail)} could not be scored" if mm_fail else ""))
            run.matches = sorted(matches, key=lambda m: m.score, reverse=True)
            if not run.matches:
                raise RuntimeError("No prospect could be scored — check the model configuration.")

            by_id = {d.prospect.id: d for d in run.dossiers}
            loc, sim = Localization(self.ctx), BuyerSimulation(self.ctx)

            def write(match):
                d = by_id[match.prospect_id]
                proposal = loc.run(company, intel, d, match)
                try:
                    proposal.simulated_objections = sim.run(intel, d)
                except Exception as err:  # noqa: BLE001 — a missing rehearsal must not cost us the proposal
                    log.warning("Simulation failed for %s: %s", d.prospect.name, err)
                return proposal

            loc_fail: list[str] = []
            run.proposals = self._step(
                run, "localization",
                lambda: self._parallel(run.matches[:TOP_PROPOSALS], write, lambda m, e: None, loc_fail),
                lambda r: f"{len(r)} Japanese proposals drafted (human approval required)"
                          + (f", {len(loc_fail)} failed" if loc_fail else ""))

            run.qa = self._step(run, "quality_assurance",
                                lambda: QualityAssurance().run(run.dossiers, run.proposals, run.market_evidence),
                                lambda r: f"QA {r.overall}: {r.verified_claims} verified / {r.unknown_claims} unknown / "
                                          f"{r.rejected_claims} rejected")

            run.next_actions = next_actions(run)
            run.status = "completed"
        except Exception as err:  # noqa: BLE001
            log.exception("Pipeline failed")
            run.status, run.error = "failed", str(err)
        run.finished_at = datetime.now(UTC)
        self._sync(run)
        return run


def next_actions(run: PipelineRun) -> list[NextAction]:
    actions: list[NextAction] = []
    intel = run.product_intelligence[0] if run.product_intelligence else None
    if intel and intel.readiness_gaps:
        actions.append(NextAction(priority=1, action=f"Close readiness gap: {intel.readiness_gaps[0]}"))
    if intel and intel.regulatory_flags:
        actions.append(NextAction(priority=1, action=(
            f"Verify {len(intel.regulatory_flags)} regulatory topics with an importer or customs broker "
            "before quoting prices.")))
    if any(c.is_illustrative for c in run.candidates):
        actions.append(NextAction(priority=1, action=(
            "Replace illustrative prospects with real, verified companies (live mode or curated seed file).")))
    unreachable = [d.prospect.name for d in run.dossiers
                   if not d.business_activities and not d.prospect.is_illustrative]
    if unreachable:
        actions.append(NextAction(priority=2, action=(
            f"Research {len(unreachable)} prospect(s) manually — website could not be analysed: "
            + ", ".join(unreachable[:3]) + ("…" if len(unreachable) > 3 else ""))))
    for p in run.proposals:
        if p.placeholders_to_fill:
            actions.append(NextAction(priority=2, related_prospect_id=p.prospect_id, action=(
                f"Complete {len(p.placeholders_to_fill)} placeholder(s) and approve the proposal to {p.prospect_name}.")))
    actions.append(NextAction(priority=3, owner="buyer", action=(
        "Record every real buyer reply in the pipeline so prioritisation learns from the market.")))
    return sorted(actions, key=lambda a: a.priority)
