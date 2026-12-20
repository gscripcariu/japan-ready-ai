"""Workspace Copilot — answers questions ONLY from a job's artifacts, with citations.

Pipeline
  1. Build passages from the job's artifacts (evidence, regulatory items, pricing, matches, proposals …).
     Every passage keeps a stable reference (an evidence id such as ``ev_…`` or ``kind:key``), its source URL
     and verification status, so a citation always leads back to the workspace.
  2. Rank passages with a small dependency-free BM25 (Latin words + CJK character bigrams).
  3. Answer
       * live: Fireworks JSON-schema call, instructed to answer only from the numbered passages; every
         citation is post-validated in code and unknown numbers are dropped (with their markers in the text);
       * mock: an extractive answer quoting the top passages.
  4. Nothing relevant retrieved → ``grounded=False`` and an honest "no evidence" answer. The copilot never
     answers from general knowledge.
"""
from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import dataclass
from typing import Any, Protocol

from pydantic import BaseModel, Field, ValidationError

from agents.base import HOUSE_RULES
from core.config import Settings
from core.contracts import (
    Artifact,
    Citation,
    CompanyProfile,
    CopilotAnswer,
    FollowUpPlan,
    LandedCostScenario,
    MarketEvidence,
    MatchResult,
    NextActionList,
    ProductIntelligence,
    Proposal,
    ProspectDossier,
    QAReport,
    RegulatoryChecklist,
    Shortlist,
    SpecSheet,
)
from core.schemas import Evidence, VerificationStatus
from integrations.fireworks import LLMClient

NO_EVIDENCE = ("The workspace has no evidence on this. I can only answer from this job's artifacts — try asking about "
               "the products, regulatory checklist, pricing, prospects, proposals or follow-up plan.")
TOP_K = 8            # passages shown to the model
EXTRACTIVE_K = 3     # passages quoted in mock mode
MIN_COVERAGE = 0.25  # share of distinct query terms the best passage must contain


class ArtifactReader(Protocol):
    def list_artifacts(self, job_id: str, kind: str | None = None) -> list[Artifact]: ...


@dataclass(frozen=True)
class Passage:
    ref: str
    label: str
    text: str
    url: str | None = None
    status: VerificationStatus | None = None

    def citation(self) -> Citation:
        return Citation(ref=self.ref, label=self.label[:160], url=self.url, status=self.status)


# ---------------------------------------------------------------------------------------------------------
# Passages
# ---------------------------------------------------------------------------------------------------------
def _ev(e: Evidence, prefix: str) -> Passage:
    text = f"{prefix}{e.claim}" + (f" — excerpt: “{e.excerpt}”" if e.excerpt else "") + (f" ({e.note})" if e.note else "")
    return Passage(ref=e.id, label=f"{prefix}{e.claim}"[:160], text=text, url=e.source_url, status=e.status)


def _passages_for(a: Artifact) -> list[Passage]:  # noqa: C901 — one branch per artifact kind
    k, key, d = a.kind, a.key, a.data
    ref = f"{k}:{key}"
    if k == "producer_profile":
        c = CompanyProfile.model_validate(d)
        prods = "; ".join(f"{p.name} ({p.category}; price {p.price_range_eur or 'n/a'}; shelf life {p.shelf_life or 'n/a'}; "
                          f"certifications {', '.join(p.certifications) or 'none listed'})" for p in c.products)
        return [Passage(ref, f"Producer profile — {c.name}",
                        f"{c.name} ({c.country}): {c.description} Objective: {c.export_objectives}. Products: {prods}",
                        c.website)]
    if k == "product_intel":
        i = ProductIntelligence.model_validate(d)
        return [Passage(ref, f"Product analysis — {i.product_name}",
                        f"{i.product_name}: readiness {i.readiness_score}/100. Positioning: {i.japan_positioning} "
                        f"Channels: {', '.join(i.target_channels)}. Gaps: {'; '.join(i.readiness_gaps)}. "
                        f"Differentiators: {'; '.join(i.differentiators)}.")]
    if k == "regulatory":
        r = RegulatoryChecklist.model_validate(d)
        return [Passage(f"{ref}#{n}", f"Regulatory — {it.topic}",
                        f"{r.product_name} ({r.category}) regulation: {it.topic} — {it.authority} [{it.priority}]: "
                        f"{it.requirement_summary} Applies because: {it.applies_because} Needs human verification.",
                        it.official_source_url)
                for n, it in enumerate(r.items, 1)]
    if k == "market":
        m = MarketEvidence.model_validate(d)
        out = [Passage(ref, "Market summary", f"Market: {m.sector_summary} Channels: {', '.join(m.channels)}. "
                                              f"Risks: {'; '.join(m.risks)}.")]
        return out + [_ev(e, "Market: ") for e in m.observations]
    if k == "pricing":
        p = LandedCostScenario.model_validate(d)
        lines = "; ".join(f"{ln.label} ¥{ln.jpy_per_unit:,.0f}" for ln in p.lines)
        return [Passage(ref, f"Pricing estimate — {p.product_name}",
                        f"Pricing estimate for {p.product_name}: EXW {p.input.exw_price_eur:.2f} € at {p.input.fx_eur_jpy:g} "
                        f"JPY/€; landed cost ¥{p.landed_cost_jpy:,.0f}; importer price ¥{p.importer_price_jpy:,.0f}; "
                        f"wholesale ¥{p.wholesale_price_jpy:,.0f}; shelf price ¥{p.shelf_price_jpy:,.0f} "
                        f"(×{p.shelf_price_multiple} EXW). Lines: {lines}. Assumptions: {' '.join(p.assumptions)}")]
    if k == "specsheet":
        s = SpecSheet.model_validate(d)
        fields = "; ".join(f"{f.label_ja} / {f.label_en}: {f.value}" for f in s.fields)
        return [Passage(ref, f"商品規格書 — {s.product_name_en}",
                        f"Spec sheet (商品規格書) for {s.product_name_en} ({s.product_name_ja}): {fields}")]
    if k == "dossier":
        ds = ProspectDossier.model_validate(d)
        name = ds.prospect.name
        out = [Passage(ref, f"Dossier — {name}",
                       f"Prospect {name} ({ds.prospect.channel_type}, {ds.prospect.location or 'location n/a'}): {ds.summary} "
                       f"Open questions: {'; '.join(ds.unknowns)}.", ds.prospect.website)]
        return out + [_ev(e, f"{name}: ") for e in ds.evidence]
    if k == "match":
        mt = MatchResult.model_validate(d)
        f = mt.factors
        return [Passage(ref, f"Fit score — {mt.prospect_name}",
                        f"Fit score for {mt.prospect_name}: {mt.score} ({mt.tier}). {mt.rationale} Factors: product "
                        f"{f.product_category_fit.score}, channel {f.channel_compatibility.score}, positioning "
                        f"{f.market_positioning.score}, distribution {f.distribution_capability.score}, regional "
                        f"{f.regional_relevance.score}, evidence {f.evidence_quality.score}. Missing: "
                        f"{'; '.join(mt.missing_information)}. {mt.disclaimer}")]
    if k == "proposal":
        pr = Proposal.model_validate(d)
        obj = " ".join(f"[{o.label}] {o.objection_en} → {o.suggested_response_en}" for o in pr.simulated_objections)
        return [Passage(ref, f"Proposal draft — {pr.prospect_name}",
                        f"Japanese proposal draft to {pr.prospect_name} (status {pr.status}, human approval required). "
                        f"Subject: {pr.subject_ja}. Back-translation: {pr.back_translation_en} Placeholders to fill: "
                        f"{'; '.join(pr.placeholders_to_fill) or 'none'}. Language checks: "
                        f"{'; '.join(i.message for i in pr.language_issues) or 'none'}. Simulated objections: {obj}")]
    if k == "shortlist":
        sl = Shortlist.model_validate(d)
        return [Passage(ref, "Shortlist", f"Shortlist: {sl.rationale}")]
    if k == "followup":
        fp = FollowUpPlan.model_validate(d)
        steps = "; ".join(f"{s.prospect_name} day {s.due_in_business_days} ({s.channel}): {s.step}" for s in fp.steps[:24])
        return [Passage(ref, "Follow-up plan", f"Follow-up plan (business days): {steps}. Principles: "
                                               f"{' '.join(fp.principles)}")]
    if k == "qa":
        q = QAReport.model_validate(d)
        flagged = "; ".join(f"[{c.result}] {c.target}: {c.reason}" for c in q.checks if c.result != "pass")
        return [Passage(ref, "Quality assurance", f"QA overall {q.overall}: {q.verified_claims} verified, "
                                                  f"{q.inferred_claims} inferred, {q.unknown_claims} unknown, "
                                                  f"{q.rejected_claims} rejected claims. Flags: {flagged or 'none'}")]
    if k == "next_actions":
        na = NextActionList.model_validate(d)
        return [Passage(ref, "Next actions", "Recommended next actions: "
                        + "; ".join(f"P{a.priority} {a.action}" for a in na.actions))]
    return []


def build_passages(artifacts: list[Artifact]) -> list[Passage]:
    out: list[Passage] = []
    for a in artifacts:
        try:
            out.extend(_passages_for(a))
        except ValidationError:
            continue  # a malformed artifact is skipped, never guessed at
    return out


# ---------------------------------------------------------------------------------------------------------
# Retrieval (BM25)
# ---------------------------------------------------------------------------------------------------------
_CJK_RUN = re.compile(r"[\u3040-\u30ff\u3400-\u9fff\uff66-\uff9f]+")
_WORD = re.compile(r"[a-z0-9\u00c0-\u024f]+")
STOPWORDS = frozenset("""a an and are as at be by can could do does for from has have how i in is it its me my of on or
our should that the their them there these this to was we what when where which who why will with would you your
about any please tell show give know""".split())


def tokenize(text: str) -> list[str]:
    t = text.lower()
    tokens = [w for w in _WORD.findall(t) if len(w) > 1 and w not in STOPWORDS]
    for run in _CJK_RUN.findall(t):
        tokens.extend([run] if len(run) == 1 else [run[i:i + 2] for i in range(len(run) - 1)])
    return tokens


def bm25_rank(query: str, passages: list[Passage], k1: float = 1.5, b: float = 0.75) -> list[tuple[float, Passage]]:
    """Return (score, passage) pairs with score > 0, best first, ties broken by original order."""
    q_terms = set(tokenize(query))
    if not q_terms or not passages:
        return []
    docs = [Counter(tokenize(f"{p.label} {p.text}")) for p in passages]
    n = len(docs)
    avg = sum(sum(d.values()) for d in docs) / n or 1.0
    df = {t: sum(1 for d in docs if t in d) for t in q_terms}
    scored = []
    for idx, (p, d) in enumerate(zip(passages, docs, strict=True)):
        length = sum(d.values())
        s = 0.0
        for t in q_terms:
            tf = d.get(t, 0)
            if tf:
                idf = math.log(1 + (n - df[t] + 0.5) / (df[t] + 0.5))
                s += idf * tf * (k1 + 1) / (tf + k1 * (1 - b + b * length / avg))
        if s > 0:
            scored.append((s, idx, p))
    scored.sort(key=lambda x: (-x[0], x[1]))
    return [(s, p) for s, _, p in scored]


def coverage(query: str, passage: Passage) -> float:
    q = set(tokenize(query))
    if not q:
        return 0.0
    doc = set(tokenize(f"{passage.label} {passage.text}"))
    return len(q & doc) / len(q)


# ---------------------------------------------------------------------------------------------------------
# Answering
# ---------------------------------------------------------------------------------------------------------
SYSTEM = HOUSE_RULES + """
Role: Workspace Copilot. Answer the user's question using ONLY the numbered passages from their workspace.
Cite every statement with passage numbers in square brackets, e.g. [2]. If the passages do not contain the
answer, set grounded=false and say so plainly — never use outside knowledge, never guess names, contacts,
prices or buying interest. Keep the evidence labels: say when something is unverified, inferred, an estimate,
or AI-simulated. Answer in the language of the question, in at most 150 words."""


class CopilotDraft(BaseModel):
    answer: str
    citations: list[int] = Field(default_factory=list, description="Passage numbers (1-based) that support the answer.")
    grounded: bool = True


def _extractive(question: str, ranked: list[tuple[float, Passage]]) -> tuple[str, list[Passage]]:
    top = [p for _, p in ranked[:EXTRACTIVE_K]]
    lines = ["Most relevant workspace passages (extractive answer, mock mode):"]
    for i, p in enumerate(top, 1):
        tag = f" [{p.status.value}]" if p.status else ""
        text = p.text if len(p.text) <= 320 else p.text[:317].rstrip() + "…"
        lines.append(f"[{i}] {text}{tag}")
    return "\n".join(lines), top


def _strip_invalid_markers(text: str, valid: set[int]) -> str:
    def repl(m: re.Match[str]) -> str:
        nums = [int(x) for x in re.findall(r"\d+", m.group(0))]
        keep = [str(x) for x in nums if x in valid]
        return f"[{', '.join(keep)}]" if keep else ""
    return re.sub(r"\[(\d+(?:\s*,\s*\d+)*)\]", repl, text).strip()


def answer(store: ArtifactReader, settings: Settings, job_id: str, question: str,
           llm: LLMClient | None = None) -> CopilotAnswer:
    mode: Any = settings.effective_mode
    question = question.strip()
    passages = build_passages(store.list_artifacts(job_id))
    ranked = bm25_rank(question, passages)
    if not ranked or coverage(question, ranked[0][1]) < MIN_COVERAGE:
        return CopilotAnswer(question=question, answer=NO_EVIDENCE, citations=[], grounded=False, mode=mode)

    if settings.is_mock:
        text, cited = _extractive(question, ranked)
        return CopilotAnswer(question=question, answer=text, citations=[p.citation() for p in cited],
                             grounded=True, mode=mode)

    shown = [p for _, p in ranked[:TOP_K]]
    listing = "\n\n".join(f"[{i}] ({p.ref}{', ' + p.status.value if p.status else ''}) {p.text}"
                          for i, p in enumerate(shown, 1))
    client = llm or LLMClient(settings)
    draft = client.generate(
        agent="copilot", system=SYSTEM, user=f"QUESTION: {question}\n\nPASSAGES:\n{listing}",
        output_model=CopilotDraft, temperature=0.1, max_tokens=800,
        mock_factory=lambda: CopilotDraft(answer=_extractive(question, ranked)[0], citations=[1], grounded=True),
    )
    valid = [n for n in dict.fromkeys(draft.citations) if 1 <= n <= len(shown)]
    if not draft.grounded or not valid:
        return CopilotAnswer(question=question, answer=NO_EVIDENCE, citations=[], grounded=False, mode=mode)
    text = _strip_invalid_markers(draft.answer, set(valid)) or NO_EVIDENCE
    return CopilotAnswer(question=question, answer=text, citations=[shown[n - 1].citation() for n in valid],
                         grounded=True, mode=mode)
