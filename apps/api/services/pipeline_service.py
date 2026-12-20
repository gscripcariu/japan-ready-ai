"""Glue between the API, the orchestrator and storage."""
from __future__ import annotations

from agents.base import AgentContext
from agents.localization import find_placeholders, language_issues
from agents.orchestrator import Orchestrator
from core.config import Settings
from core.repository import Repository
from core.schemas import BuyerResponse, PipelineRun, Project, Proposal
from core.scoring import adjusted_score, tier_for


class PipelineService:
    def __init__(self, repo: Repository, settings: Settings):
        self.repo, self.settings = repo, settings

    def create_run(self, project: Project) -> PipelineRun:
        """Register a new run (status "running") and link it to the project, before any work starts."""
        run = PipelineRun(project_id=project.id, mode=self.settings.effective_mode)
        self.repo.save_run(run)
        project.run_ids.append(run.id)
        self.repo.save_project(project)
        return run

    def execute(self, project: Project, run: PipelineRun) -> PipelineRun:
        """Run the workflow, persisting after every step so clients can poll progress."""
        orch = Orchestrator(AgentContext(settings=self.settings), on_step=self.repo.save_run)
        run = orch.run(project, run)
        self.repo.save_run(run)
        return run

    def start_run(self, project: Project) -> PipelineRun:
        """Synchronous convenience: create and execute in one call (tests, CLI, mock demo)."""
        return self.execute(project, self.create_run(project))

    def find_proposal(self, proposal_id: str) -> tuple[PipelineRun, Proposal] | None:
        for project in self.repo.list_projects():
            for rid in project.run_ids:
                run = self.repo.get_run(rid)
                if run:
                    for p in run.proposals:
                        if p.id == proposal_id:
                            return run, p
        return None

    def approve(self, proposal_id: str, subject: str | None, body: str | None) -> Proposal:
        found = self.find_proposal(proposal_id)
        if not found:
            raise KeyError(proposal_id)
        run, p = found
        if subject:
            p.subject_ja = subject
        if body:
            p.body_ja = body
        p.placeholders_to_fill = find_placeholders(p.subject_ja + p.body_ja)
        if p.placeholders_to_fill:
            raise ValueError(f"Cannot approve: {len(p.placeholders_to_fill)} 【要確認】 placeholder(s) remain.")
        p.language_issues = language_issues(p.body_ja, p.subject_ja, (p.prospect_name,))
        blocking = [i.message for i in p.language_issues if i.level == "fail"]
        if blocking:
            raise ValueError("Cannot approve: " + "; ".join(blocking))
        p.status = "approved"
        self.repo.save_run(run)
        return p

    def record_response(self, proposal_id: str, outcome: str, notes: str) -> BuyerResponse:
        found = self.find_proposal(proposal_id)
        if not found:
            raise KeyError(proposal_id)
        run, p = found
        if p.status == "draft":
            raise ValueError("Approve and send the proposal before recording a buyer response.")
        resp = BuyerResponse(proposal_id=proposal_id, outcome=outcome, notes=notes)
        self.repo.save_response(resp)
        p.status = "replied" if outcome in {"positive", "neutral"} else ("declined" if outcome == "negative" else "sent")
        self.repo.save_run(run)
        return resp

    def ranking(self, run: PipelineRun) -> list[dict]:
        """Learning loop: original score adjusted by REAL buyer outcomes."""
        responses = self.repo.list_responses()
        by_prospect: dict[str, list[str]] = {}
        proposal_to_prospect = {p.id: p.prospect_id for p in run.proposals}
        for r in responses:
            pid = proposal_to_prospect.get(r.proposal_id)
            if pid:
                by_prospect.setdefault(pid, []).append(r.outcome)
        rows = []
        for m in run.matches:
            outcomes = by_prospect.get(m.prospect_id, [])
            adj = adjusted_score(m.score, outcomes)
            rows.append({"prospect_id": m.prospect_id, "prospect_name": m.prospect_name, "model_score": m.score,
                         "adjusted_score": adj, "tier": tier_for(adj), "real_outcomes": outcomes})
        return sorted(rows, key=lambda r: r["adjusted_score"], reverse=True)
