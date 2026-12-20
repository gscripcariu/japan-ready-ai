"use client";
import { useEffect, useState } from "react";
import { Callout, Empty, Icon, Panel, Spinner, StageBadge } from "@/components/ui";
import { api, errorText } from "@/lib/api";
import { CHANNEL_LABEL, placeholdersIn, shortName } from "@/lib/format";
import { HighlightPlaceholders } from "@/lib/markdown";
import type { BuyerOutcome, PipelineStage, Proposal, ProspectView } from "@/lib/types";
import type { Ctx } from "./shared";

const OUTCOMES: { v: BuyerOutcome; label: string; ja: string }[] = [
  { v: "positive", label: "Positive", ja: "前向き" },
  { v: "neutral", label: "Neutral", ja: "保留" },
  { v: "negative", label: "Declined", ja: "見送り" },
  { v: "no_reply", label: "No reply", ja: "返信なし" },
];

export function ProposalsTab({ ctx }: { ctx: Ctx }) {
  const { ws, params, setParam } = ctx;
  const order = ws.shortlist?.prospect_ids ?? [];
  const withProposals = ws.prospects
    .filter((p) => p.proposal)
    .sort((a, b) => (order.indexOf(a.candidate.id) + 1 || 99) - (order.indexOf(b.candidate.id) + 1 || 99));
  const selectedId = params.get("p");
  const current = withProposals.find((p) => p.candidate.id === selectedId) ?? withProposals[0];

  if (!current) {
    return <Empty title="No proposals yet" icon="mail">Japanese letters are drafted for the shortlisted buyers after matchmaking.</Empty>;
  }
  return (
    <div className="grid min-w-0 gap-6 lg:grid-cols-[17rem_minmax(0,1fr)]">
      <nav aria-label="Proposals" className="min-w-0">
        <ul className="flex gap-2 overflow-x-auto pb-1 lg:flex-col lg:overflow-visible">
          {withProposals.map((p, i) => {
            const pr = p.proposal!;
            const left = placeholdersIn(pr.subject_ja + pr.body_ja).length;
            const fails = pr.language_issues.filter((x) => x.level === "fail").length;
            const sel = p.candidate.id === current.candidate.id;
            return (
              <li key={p.candidate.id} className="shrink-0 lg:shrink">
                <button onClick={() => setParam("p", p.candidate.id)} aria-current={sel ? "true" : undefined}
                  className={`w-60 rounded-lg border p-3 text-left transition-colors lg:w-full ${sel ? "border-[var(--ink)] bg-[var(--card)] shadow-sm" : "border-[var(--line)] bg-[color-mix(in_srgb,var(--card)_60%,transparent)] hover:border-[var(--ink-3)]"}`}>
                  <div className="flex items-center gap-2">
                    <span className={`num grid h-6 w-6 place-items-center rounded-full text-[11px] font-bold ${sel ? "bg-[var(--shu)] text-white" : "bg-[var(--paper-2)] text-[var(--ink-2)]"}`}>{i + 1}</span>
                    <span className="truncate text-[13.5px] font-semibold">{shortName(p.candidate.name)}</span>
                  </div>
                  <div className="mt-2 flex flex-wrap gap-1">
                    <StatusPill status={pr.status} />
                    {left > 0 && <span className="badge b-rejected">{left} 要確認</span>}
                    {fails > 0 && <span className="badge b-rejected">{fails} fail</span>}
                    {left === 0 && fails === 0 && pr.status === "draft" && <span className="badge b-verified">Ready</span>}
                  </div>
                </button>
              </li>
            );
          })}
        </ul>
        <p className="mt-3 hidden text-[12px] leading-relaxed text-[var(--ink-3)] lg:block">
          The platform never sends e-mail. Approving only marks a letter as ready; you send it yourself.
        </p>
      </nav>
      <ProposalDetail key={current.candidate.id + current.proposal!.status} p={current} ctx={ctx} />
    </div>
  );
}

function StatusPill({ status }: { status: Proposal["status"] }) {
  const cls = status === "draft" ? "b-neutral" : status === "declined" ? "b-rejected" : "b-verified";
  return <span className={`badge ${cls}`}>{status === "draft" ? "Draft" : status[0].toUpperCase() + status.slice(1)}</span>;
}

function ProposalDetail({ p, ctx }: { p: ProspectView; ctx: Ctx }) {
  const pr = p.proposal!;
  const [editing, setEditing] = useState(false);
  const [subject, setSubject] = useState(pr.subject_ja);
  const [body, setBody] = useState(pr.body_ja);
  const [approver, setApprover] = useState("");
  const [busy, setBusy] = useState<null | "approve" | "response">(null);
  const [msg, setMsg] = useState<{ tone: "ok" | "danger" | "info"; text: string } | null>(null);
  const [outcome, setOutcome] = useState<BuyerOutcome | null>(null);
  const [notes, setNotes] = useState("");
  useEffect(() => { setSubject(pr.subject_ja); setBody(pr.body_ja); }, [pr.subject_ja, pr.body_ja]);

  const edited = subject !== pr.subject_ja || body !== pr.body_ja;
  const left = placeholdersIn(subject + body);
  const fails = pr.language_issues.filter((i) => i.level === "fail");
  const warns = pr.language_issues.filter((i) => i.level === "warn");
  const blockingFails = edited ? [] : fails; // edited text is re-checked by the server on approval
  const canApprove = pr.status === "draft" && left.length === 0 && blockingFails.length === 0 && approver.trim().length >= 2;
  const reasons = [
    left.length ? `${left.length} 【要確認】 placeholder${left.length > 1 ? "s" : ""} still in the letter` : null,
    blockingFails.length ? `${blockingFails.length} failed language check${blockingFails.length > 1 ? "s" : ""} (edit the letter to fix)` : null,
    approver.trim().length < 2 ? "enter your name as approver" : null,
  ].filter(Boolean) as string[];
  const canRespond = pr.status !== "draft";

  async function approve() {
    setBusy("approve");
    setMsg(null);
    try {
      if (ctx.source === "offline") {
        ctx.update((ws) => ({
          ...ws,
          prospects: ws.prospects.map((x) => x.candidate.id === p.candidate.id && x.proposal
            ? { ...x, stage: "approved", proposal: { ...x.proposal, subject_ja: subject, body_ja: body, status: "approved", placeholders_to_fill: [] } } : x),
        }));
        setMsg({ tone: "ok", text: "Approved (offline demo — kept in this tab only). Nothing was sent." });
      } else {
        await api.approve(ctx.jobId, p.candidate.id, { approved_by: approver.trim(), ...(edited ? { subject_ja: subject, body_ja: body } : {}) });
        await ctx.refresh();
        setMsg({ tone: "ok", text: "Approved. The letter is ready for you to send from your own mailbox — nothing was sent by the platform." });
      }
      setEditing(false);
    } catch (e) {
      setMsg({ tone: "danger", text: errorText(e) });
    } finally {
      setBusy(null);
    }
  }

  async function record() {
    if (!outcome) return;
    setBusy("response");
    setMsg(null);
    try {
      if (ctx.source === "offline") {
        const stage: PipelineStage = outcome === "negative" ? "declined" : outcome === "no_reply" ? p.stage : "replied";
        ctx.update((ws) => ({
          ...ws,
          prospects: ws.prospects.map((x) => x.candidate.id === p.candidate.id
            ? { ...x, stage, responses: [...x.responses, { proposal_id: pr.id, outcome, notes, recorded_at: new Date().toISOString() }] } : x),
        }));
      } else {
        await api.respond(ctx.jobId, p.candidate.id, { outcome, notes });
        await ctx.refresh();
      }
      setMsg({ tone: "ok", text: "Real response recorded. It feeds the learning loop that re-ranks similar buyers." });
      setOutcome(null);
      setNotes("");
    } catch (e) {
      setMsg({ tone: "danger", text: errorText(e) });
    } finally {
      setBusy(null);
    }
  }

  return (
    <div className="min-w-0 space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0">
          <div className="eyebrow">Proposal to</div>
          <h2 className="mt-1 text-[20px] font-semibold leading-snug">{p.candidate.name}</h2>
          <div className="mt-1.5 flex flex-wrap items-center gap-1.5 text-[12.5px] text-[var(--ink-2)]">
            <StageBadge stage={p.stage} /> <span>{CHANNEL_LABEL[p.candidate.channel_type]}{p.candidate.location ? ` · ${p.candidate.location}` : ""}</span>
            <button className="link ml-1" onClick={() => ctx.go("buyers", { p: p.candidate.id })}>View dossier</button>
          </div>
        </div>
        {pr.status === "draft" && (
          <button className={`btn ${editing ? "btn-primary" : ""}`} onClick={() => setEditing((e) => !e)} aria-pressed={editing}>
            <Icon name={editing ? "check" : "edit"} /> {editing ? "Done editing" : "Edit letter"}
          </button>
        )}
      </div>

      {msg && <Callout tone={msg.tone}>{msg.text}</Callout>}

      {/* Letter */}
      <section aria-label="Japanese letter" className="relative overflow-hidden rounded-xl border border-[var(--line-2)] bg-[#fffdf8] shadow-[0_18px_40px_-28px_rgba(31,29,26,0.35)]">
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[var(--line)] bg-[var(--paper)] px-5 py-3 text-[12px] text-[var(--ink-2)]">
          <span className="flex items-center gap-2"><Icon name="mail" /> 日本語の提案書 · Japanese introduction letter</span>
          <span className={`font-semibold ${left.length ? "text-[var(--shu)]" : "text-[var(--matcha)]"}`} aria-live="polite">
            {left.length ? `${left.length} placeholder${left.length > 1 ? "s" : ""} to fill` : "No placeholders left"}
          </span>
        </div>
        {editing ? (
          <div className="space-y-3 p-5">
            <label className="block">
              <span className="field-label">件名 · Subject</span>
              <input className="input jp" value={subject} onChange={(e) => setSubject(e.target.value)} />
            </label>
            <label className="block">
              <span className="field-label">本文 · Body</span>
              <textarea className="input jp min-h-[420px] text-[15px]" style={{ lineHeight: 1.9 }} value={body} onChange={(e) => setBody(e.target.value)} spellCheck={false} />
            </label>
            {left.length > 0 && (
              <div className="flex flex-wrap gap-1.5 text-[12px]">
                <span className="text-[var(--ink-3)]">Still to fill:</span>
                {left.map((x) => <mark key={x} className="placeholder jp text-[12px]" style={{ lineHeight: 1.4 }}>{x}</mark>)}
              </div>
            )}
            {edited && <button className="btn btn-sm btn-ghost" onClick={() => { setSubject(pr.subject_ja); setBody(pr.body_ja); }}>Revert to the agent’s draft</button>}
          </div>
        ) : (
          <div className="px-5 py-6 sm:px-10 sm:py-8">
            <div className="jp border-b border-[var(--line)] pb-3 text-[16px] font-semibold" style={{ lineHeight: 1.7 }}>
              <span className="mr-2 text-[12px] font-normal text-[var(--ink-3)]">件名</span><HighlightPlaceholders text={subject} />
            </div>
            <div className="jp mt-4 whitespace-pre-wrap break-words text-[15px] text-[var(--ink)]" style={{ lineHeight: 2.05 }}>
              <HighlightPlaceholders text={body} />
            </div>
          </div>
        )}
      </section>

      <div className="grid min-w-0 gap-6 xl:grid-cols-2">
        <Panel eyebrow="Deterministic checks" title="Language check">
          {pr.language_issues.length === 0 ? (
            <p className="flex items-center gap-2 text-[13.5px] text-[var(--matcha)]"><Icon name="check" /> All Japanese-letter checks passed.</p>
          ) : (
            <ul className="space-y-2">
              {[...fails, ...warns].map((i) => (
                <li key={i.code + i.message} className={`rounded-lg border p-3 text-[13px] ${i.level === "fail" ? "border-[color-mix(in_srgb,var(--shu)_35%,transparent)] bg-[var(--shu-soft)]" : "border-[color-mix(in_srgb,var(--ochre)_35%,transparent)] bg-[var(--ochre-soft)]"}`}>
                  <div className="flex items-center gap-2">
                    <span className={`badge ${i.level === "fail" ? "b-rejected" : "b-inferred"}`}>{i.level === "fail" ? "Fail" : "Warning"}</span>
                    <code className="font-mono text-[11.5px] text-[var(--ink-3)]">{i.code}</code>
                  </div>
                  <p className="mt-1.5 leading-snug">{i.message}</p>
                </li>
              ))}
            </ul>
          )}
          {edited && fails.length > 0 && <p className="mt-3 text-[12px] text-[var(--ink-3)]">You edited the letter — the server re-runs these checks when you approve.</p>}
        </Panel>

        <Panel eyebrow="For your eyes" title="Back-translation (EN)">
          <p className="text-[13.5px] leading-relaxed text-[var(--ink-2)]">{pr.back_translation_en}</p>
          {edited && <p className="mt-2 text-[12px] text-[var(--ochre)]">Back-translation reflects the agent’s draft, not your edits.</p>}
        </Panel>

        <Panel eyebrow="Japanese business etiquette" title="Cultural notes">
          <ul className="space-y-2">
            {pr.cultural_notes.map((n) => <li key={n} className="flex gap-2.5 text-[13.5px] leading-snug"><span className="jp mt-0.5 text-[var(--shu)]">・</span>{n}</li>)}
          </ul>
        </Panel>

        <Panel eyebrow="Rehearsal" title="Likely objections" right={<span className="badge b-inferred">AI-simulated — not real buyer feedback</span>}>
          {pr.simulated_objections.length === 0 ? <p className="text-[13px] text-[var(--ink-3)]">None generated.</p> : (
            <ul className="space-y-3">
              {pr.simulated_objections.map((o) => (
                <li key={o.objection_en} className="rounded-lg border border-dashed border-[var(--line-2)] bg-[var(--card)] p-3.5">
                  <p className="jp text-[14px]" style={{ lineHeight: 1.8 }}>「{o.objection_ja}」</p>
                  <p className="mt-1 text-[12.5px] italic text-[var(--ink-2)]">{o.objection_en}</p>
                  <p className="mt-2 text-[13px]"><span className="font-semibold">Suggested answer:</span> {o.suggested_response_en}</p>
                  <p className="mt-1.5 text-[10.5px] uppercase tracking-wider text-[var(--ochre)]">{o.label}</p>
                </li>
              ))}
            </ul>
          )}
        </Panel>
      </div>

      {/* Approval + responses */}
      <div className="grid min-w-0 gap-6 xl:grid-cols-2">
        <Panel eyebrow="Human approval" title={pr.status === "draft" ? "Approve this letter" : "Approved"}>
          {pr.status === "draft" ? (
            <>
              <label className="block">
                <span className="field-label">Approved by</span>
                <input className="input" placeholder="Your full name" value={approver} onChange={(e) => setApprover(e.target.value)} autoComplete="name" />
              </label>
              <button className="btn btn-shu mt-3 w-full sm:w-auto" onClick={approve} disabled={!canApprove || busy !== null} aria-describedby="approve-why">
                {busy === "approve" ? <Spinner label="Approving…" /> : <><Icon name="check" /> Approve — mark ready to send</>}
              </button>
              <p id="approve-why" className="mt-2 text-[12.5px] text-[var(--ink-3)]">
                {reasons.length ? <>Approval is locked: {reasons.join("; ")}.</> : "Approval changes the status only. You send the letter yourself."}
              </p>
            </>
          ) : (
            <p className="flex items-center gap-2 text-[13.5px] text-[var(--matcha)]"><Icon name="check" /> Status: <strong>{pr.status}</strong>. Send it from your own mailbox; then record the buyer’s real response.</p>
          )}
        </Panel>

        <Panel eyebrow="Learning loop" title="Record the real response">
          {!canRespond ? (
            <p className="text-[13px] text-[var(--ink-3)]">Available after the letter is approved and sent. Only real replies are recorded — never simulated ones.</p>
          ) : (
            <>
              <div role="radiogroup" aria-label="Buyer outcome" className="grid grid-cols-2 gap-2 sm:grid-cols-4">
                {OUTCOMES.map((o) => (
                  <button key={o.v} role="radio" aria-checked={outcome === o.v} onClick={() => setOutcome(o.v)}
                    className={`rounded-lg border px-2 py-2 text-center text-[13px] transition-colors ${outcome === o.v ? "border-[var(--ink)] bg-[var(--ink)] text-[var(--paper)]" : "border-[var(--line-2)] bg-[var(--card)] hover:border-[var(--ink-3)]"}`}>
                    <span className="block font-semibold">{o.label}</span><span className="jp block text-[11px] opacity-70" style={{ lineHeight: 1.5 }}>{o.ja}</span>
                  </button>
                ))}
              </div>
              <label className="mt-3 block">
                <span className="field-label">Notes</span>
                <textarea className="input" rows={2} value={notes} onChange={(e) => setNotes(e.target.value)} placeholder="What did they say? Samples requested? Next step?" />
              </label>
              <button className="btn btn-primary mt-3" disabled={!outcome || busy !== null} onClick={record}>
                {busy === "response" ? <Spinner label="Saving…" /> : "Save response"}
              </button>
              {p.responses.length > 0 && (
                <ul className="mt-4 space-y-1.5 border-t border-[var(--line)] pt-3 text-[13px]">
                  {p.responses.map((r, i) => <li key={i}><span className="badge b-neutral mr-2">{r.outcome.replace("_", " ")}</span>{r.notes || <span className="text-[var(--ink-3)]">no notes</span>}</li>)}
                </ul>
              )}
            </>
          )}
        </Panel>
      </div>
    </div>
  );
}
