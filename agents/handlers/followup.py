"""Follow-up Planner — business-day cadence per drafted proposal. Deterministic; nothing is sent."""
from __future__ import annotations

from typing import Literal

from core.contracts import FollowUpPlan, FollowUpStep, HandlerResult, Proposal, ProspectDossier, Shortlist, Task
from core.runtime import TaskContext

Channel = Literal["email", "phone", "sample", "meeting", "trade_fair", "other"]

# (business day, channel, step, note) — day 0 is the day a human sends the approved proposal.
CADENCE: tuple[tuple[int, Channel, str, str], ...] = (
    (0, "email", "Send the approved first-contact proposal",
     "Only after a human has filled every 【要確認】 placeholder and approved the draft. Send from your own mailbox."),
    (8, "email", "Polite follow-up email (お伺い)",
     "Refer to the first message, re-attach the 商品規格書 and keep the ask small. Silence is common, not a final no."),
    (12, "sample", "Offer samples with documentation",
     "Offer a small sample shipment with ingredient list, shelf life and certificate copies; ask where to send it."),
    (15, "phone", "Short courtesy call to confirm receipt",
     "Only if the company publishes a contact number; ask which department handles new suppliers."),
    (25, "meeting", "Propose a 15-minute online meeting or a trade-fair meeting",
     "Suggest two or three time slots in Japan time, or meeting at a food trade fair the buyer attends."),
    (45, "other", "Close the loop and record the outcome",
     "If there is still no reply, close politely, record 'no_reply' in the pipeline and revisit next season."),
)

PRINCIPLES = [
    "Nothing is sent by the platform: every message is sent by a person, after approval.",
    "Business days exclude weekends and Japanese public holidays (Golden Week, Obon, New Year).",
    "Avoid starting outreach in the last week of December or during Golden Week.",
    "Keep each follow-up shorter than the previous one and never apply pressure.",
    "Record every real reply in the pipeline — the ranking learns from real outcomes, never from simulations.",
]


def handle(ctx: TaskContext, task: Task) -> HandlerResult:
    shortlist = ctx.artifact("shortlist", "main", Shortlist)
    proposals = ctx.artifacts("proposal", Proposal)
    dossiers = ctx.artifacts("dossier", ProspectDossier)
    ordered = [proposals[pid] for pid in (shortlist.prospect_ids if shortlist else []) if pid in proposals]
    ordered += [p for pid, p in proposals.items() if p not in ordered]
    steps: list[FollowUpStep] = []
    for p in ordered:
        d = dossiers.get(p.prospect_id)
        illustrative = bool(d and d.prospect.is_illustrative)
        for day, channel, step, note in CADENCE:
            steps.append(FollowUpStep(
                prospect_id=p.prospect_id, prospect_name=p.prospect_name, step=step, due_in_business_days=day,
                channel=channel, note=("ILLUSTRATIVE — practice only. " if illustrative else "") + note))
    missing = [pid for pid in (shortlist.prospect_ids if shortlist else []) if pid not in proposals]
    if missing:
        ctx.log(f"{len(missing)} shortlisted prospect(s) have no proposal and no follow-up plan.", "warn")
    plan = FollowUpPlan(steps=steps, principles=PRINCIPLES)
    ctx.put("followup", "main", plan)
    ctx.log(f"Follow-up cadence for {len(ordered)} prospect(s), {len(steps)} step(s).")
    return HandlerResult(detail=f"{len(steps)} steps for {len(ordered)} prospect(s)")
