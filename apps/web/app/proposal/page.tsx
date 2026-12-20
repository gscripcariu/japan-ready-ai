"use client";
import Link from "next/link";
import { useEffect, useState } from "react";
import { Banner, Panel } from "@/components/ui";
import { useQueryParam, useRun } from "@/components/useRun";
import { post, withRun } from "@/lib/api";
import type { Proposal } from "@/lib/types";

/** Render 【要確認：…】 placeholders as highlighted chips so nobody sends them by accident. */
function Highlighted({ text }: { text: string }) {
  const parts = text.split(/(【要確認[:：][^】]+】)/g);
  return (
    <>
      {parts.map((part, i) =>
        part.startsWith("【要確認") ? <mark key={i} className="placeholder">{part}</mark> : <span key={i}>{part}</span>,
      )}
    </>
  );
}

export default function ProposalPage() {
  const id = useQueryParam("id");
  const data = useRun();
  const [body, setBody] = useState("");
  const [editing, setEditing] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [status, setStatus] = useState<string | null>(null);
  const proposal = data?.run.proposals.find((p) => p.id === id);

  useEffect(() => {
    if (proposal) { setBody(proposal.body_ja); setStatus(proposal.status); }
  }, [proposal]);

  if (!data) return <p className="text-sm">Loading…</p>;
  if (!proposal) return <p>Proposal not found. <Link href="/" className="underline">Back</Link></p>;
  const open = (body.match(/【要確認[:：][^】]+】/g) || []).length;

  async function approve() {
    setMessage(null);
    try {
      const p = await post<Proposal>(`/proposal?id=${id}/approve`, { approved_by: "founder", body_ja: body });
      setStatus(p.status); setMessage("Approved. Send it yourself from your own mailbox, then record the reply here.");
    } catch (e) { setMessage((e as Error).message); }
  }
  async function record(outcome: string) {
    setMessage(null);
    try {
      await post(`/proposal?id=${id}/response`, { outcome });
      setMessage(`Recorded real buyer outcome: ${outcome}. Prioritisation updated.`);
    } catch (e) { setMessage((e as Error).message); }
  }

  return (
    <div>
      <Banner mode={data.run.mode} source={data.source} illustrative={data.project?.company.is_illustrative} />
      <Link href={withRun(`/prospect?id=${proposal.prospect_id}`, data)} className="text-sm text-[var(--ink-2)] hover:text-[var(--shu)]">← Dossier</Link>
      <div className="mb-6 mt-2">
        <div className="eyebrow">Japanese commercial proposal · status: {status} · human approval required</div>
        <h1 className="mt-1 text-3xl font-semibold">→ {proposal.prospect_name}</h1>
      </div>

      <div className="grid gap-6 lg:grid-cols-5">
        <div className="space-y-6 lg:col-span-3">
          <Panel eyebrow="件名 / Subject" title={proposal.subject_ja}
                 right={<button className="btn btn-ghost text-xs" onClick={() => setEditing(!editing)}>{editing ? "Preview" : "Edit"}</button>}>
            {editing ? (
              <textarea className="jp min-h-[420px] text-sm" value={body} onChange={(e) => setBody(e.target.value)} />
            ) : (
              <div className="jp whitespace-pre-wrap text-[15px]"><Highlighted text={body} /></div>
            )}
            <div className="mt-4 flex flex-wrap items-center gap-3 border-t border-[var(--line)] pt-4">
              <button className="btn btn-primary disabled:opacity-40" disabled={open > 0} onClick={approve}>Approve draft</button>
              <span className="text-xs text-[var(--ink-2)]">
                {open > 0 ? `${open} 【要確認】 placeholder(s) left — fill or delete them to approve.` : "Ready for your approval."}
              </span>
            </div>
            {message && <p className="mt-3 text-sm text-[var(--ai)]">{message}</p>}
          </Panel>
          <Panel eyebrow="Learning loop" title="Record the REAL buyer response">
            <p className="mb-3 text-sm text-[var(--ink-2)]">Only after you have actually sent the approved email.</p>
            <div className="flex flex-wrap gap-2">
              {["positive", "neutral", "no_reply", "negative"].map((o) => (
                <button key={o} className="btn btn-ghost text-sm" onClick={() => record(o)}>{o.replace("_", " ")}</button>
              ))}
            </div>
          </Panel>
        </div>

        <div className="space-y-6 lg:col-span-2">
          {proposal.language_issues?.length > 0 && (
            <Panel eyebrow="Automatic Japanese checks" title="Fix before approving">
              <ul className="space-y-2 text-sm">
                {proposal.language_issues.map((i) => (
                  <li key={i.code + i.message} className="flex gap-2">
                    <span className={`badge ${i.level === "fail" ? "b-rejected" : "b-inferred"}`}>{i.level}</span>
                    <span>{i.message}</span>
                  </li>
                ))}
              </ul>
            </Panel>
          )}
          <Panel eyebrow="Back-translation" title="What it says in English">
            <p className="text-sm leading-relaxed">{proposal.back_translation_en}</p>
          </Panel>
          <Panel eyebrow="Cultural notes" title="Before you send">
            <ul className="list-disc space-y-2 pl-5 text-sm">{proposal.cultural_notes.map((n) => <li key={n}>{n}</li>)}</ul>
          </Panel>
          <Panel eyebrow="AI-simulated — not real buyer feedback" title="Rehearse likely objections">
            <ul className="space-y-4 text-sm">
              {proposal.simulated_objections.map((o) => (
                <li key={o.objection_en}>
                  <div className="jp text-[var(--ink-2)]">{o.objection_ja}</div>
                  <div className="font-medium">{o.objection_en}</div>
                  <div className="mt-1 text-[var(--matcha)]">→ {o.suggested_response_en}</div>
                </li>
              ))}
            </ul>
          </Panel>
        </div>
      </div>
    </div>
  );
}
