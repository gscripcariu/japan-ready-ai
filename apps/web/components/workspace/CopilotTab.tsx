"use client";
import { useEffect, useRef, useState, type FormEvent } from "react";
import { Callout, Icon, Spinner } from "@/components/ui";
import { api, errorText } from "@/lib/api";
import { EVIDENCE_LABEL, safeHttpUrl, shortName } from "@/lib/format";
import { copilotOffline } from "@/lib/offline";
import type { Citation, CopilotAnswer } from "@/lib/types";
import type { Ctx } from "./shared";

type Turn = { q: string; a?: CopilotAnswer; error?: string };

export function CopilotTab({ ctx }: { ctx: Ctx }) {
  const { ws } = ctx;
  const [turns, setTurns] = useState<Turn[]>([]);
  const [q, setQ] = useState("");
  const [busy, setBusy] = useState(false);
  const endRef = useRef<HTMLDivElement>(null);
  useEffect(() => { endRef.current?.scrollIntoView({ behavior: "smooth", block: "end" }); }, [turns]);

  const p1 = ws.products[0]?.input.name;
  const top = ws.prospects[0]?.candidate.name;
  const suggestions = [
    p1 ? `What is the estimated shelf price for ${p1} in Japan?` : "What will my product cost on a Japanese shelf?",
    "What could block my first shipment at Japanese customs?",
    top ? `Why is ${shortName(top)} ranked first?` : "Which buyer has the strongest verified evidence?",
    "What should I do this week?",
  ];

  async function ask(question: string) {
    const text = question.trim();
    if (text.length < 2 || busy) return;
    setQ("");
    setBusy(true);
    setTurns((t) => [...t, { q: text }]);
    try {
      const a = ctx.source === "offline" ? copilotOffline(ws, text) : await api.copilot(ctx.jobId, text);
      setTurns((t) => t.map((x, i) => (i === t.length - 1 ? { ...x, a } : x)));
    } catch (e) {
      setTurns((t) => t.map((x, i) => (i === t.length - 1 ? { ...x, error: errorText(e) } : x)));
    } finally {
      setBusy(false);
    }
  }
  const submit = (e: FormEvent) => { e.preventDefault(); void ask(q); };

  return (
    <div className="mx-auto grid max-w-5xl gap-6 lg:grid-cols-[minmax(0,1fr)_16rem]">
      <section className="panel flex min-h-[540px] min-w-0 flex-col" aria-label="Copilot conversation">
        <div className="flex items-center justify-between gap-3 border-b border-[var(--line)] px-5 py-3.5">
          <div className="flex items-center gap-2.5">
            <span className="grid h-8 w-8 place-items-center rounded-full bg-[var(--ink)] text-[var(--paper)]"><Icon name="spark" /></span>
            <div>
              <div className="text-[14px] font-semibold">Workspace copilot</div>
              <div className="text-[12px] text-[var(--ink-3)]">Answers only from this workspace’s evidence, with citations</div>
            </div>
          </div>
          {ctx.source === "offline" && <span className="badge b-neutral">Offline retrieval</span>}
        </div>

        <div className="min-h-0 flex-1 space-y-5 overflow-y-auto px-5 py-5" aria-live="polite">
          {turns.length === 0 && (
            <div className="py-6 text-center">
              <div className="font-display text-[22px]">Ask about your market entry</div>
              <p className="mx-auto mt-1 max-w-md text-[13.5px] text-[var(--ink-2)]">Pricing, regulations, buyers, evidence or next steps. If the workspace has no evidence for a question, the copilot says so instead of guessing.</p>
              <div className="mx-auto mt-5 grid max-w-xl gap-2 sm:grid-cols-2">
                {suggestions.map((s) => (
                  <button key={s} onClick={() => ask(s)} className="rounded-lg border border-[var(--line-2)] bg-[var(--card)] px-3.5 py-3 text-left text-[13px] leading-snug hover:border-[var(--ink-3)]">{s}</button>
                ))}
              </div>
            </div>
          )}
          {turns.map((t, i) => (
            <div key={i} className="space-y-3">
              <div className="flex justify-end">
                <div className="max-w-[85%] rounded-2xl rounded-br-sm bg-[var(--ink)] px-4 py-2.5 text-[14px] text-[var(--paper)]">{t.q}</div>
              </div>
              {t.a ? <Answer a={t.a} /> : t.error ? (
                <Callout tone="danger" title="The copilot could not answer">{t.error}</Callout>
              ) : (
                <div className="pl-1"><Spinner label="Reading the workspace…" /></div>
              )}
            </div>
          ))}
          <div ref={endRef} />
        </div>

        <form onSubmit={submit} className="flex gap-2 border-t border-[var(--line)] p-3">
          <label htmlFor="copilot-q" className="sr-only">Your question</label>
          <input id="copilot-q" className="input" placeholder="Ask a question about this analysis…" value={q} maxLength={1000} onChange={(e) => setQ(e.target.value)} disabled={busy} />
          <button type="submit" className="btn btn-primary" disabled={busy || q.trim().length < 2} aria-label="Send question"><Icon name="send" /><span className="hidden sm:inline">Ask</span></button>
        </form>
      </section>

      <aside className="space-y-4 text-[13px] text-[var(--ink-2)]">
        <div className="panel p-4">
          <div className="eyebrow">How answers are grounded</div>
          <ul className="mt-2 space-y-2">
            <li className="flex gap-2"><span className="text-[var(--matcha)]"><Icon name="check" /></span>Every answer cites the evidence or artifact it used.</li>
            <li className="flex gap-2"><span className="text-[var(--matcha)]"><Icon name="check" /></span>Citations keep their verification label.</li>
            <li className="flex gap-2"><span className="text-[var(--shu)]"><Icon name="alert" /></span>“Not grounded” means the workspace holds no evidence — treat it as a hint, not a fact.</li>
          </ul>
        </div>
        {turns.length > 0 && (
          <div className="panel p-4">
            <div className="eyebrow">Try also</div>
            <ul className="mt-2 space-y-1.5">
              {suggestions.map((s) => <li key={s}><button className="link text-left" onClick={() => ask(s)} disabled={busy}>{s}</button></li>)}
            </ul>
          </div>
        )}
      </aside>
    </div>
  );
}

function Answer({ a }: { a: CopilotAnswer }) {
  return (
    <div className="anim-in max-w-[92%] rounded-2xl rounded-bl-sm border border-[var(--line)] bg-[var(--card)] px-4 py-3">
      {!a.grounded && (
        <div className="mb-2 flex items-center gap-1.5 text-[12px] font-semibold text-[var(--shu)]"><Icon name="alert" size={14} /> Not grounded in workspace evidence</div>
      )}
      <p className="whitespace-pre-wrap text-[14px] leading-relaxed">{a.answer}</p>
      {a.citations.length > 0 && (
        <div className="mt-3 flex flex-wrap gap-1.5 border-t border-[var(--line)] pt-3">
          {a.citations.map((c, i) => <CitationChip key={c.ref + i} c={c} n={i + 1} />)}
        </div>
      )}
      <div className="mt-2 text-[11px] uppercase tracking-wider text-[var(--ink-3)]">{a.mode === "live" ? "Live model" : "Mock / deterministic"}</div>
    </div>
  );
}

function CitationChip({ c, n }: { c: Citation; n: number }) {
  const cls = c.status ? `b-${c.status}` : "b-neutral";
  const href = safeHttpUrl(c.url);
  const inner = (
    <>
      <span className="num font-bold">[{n}]</span>
      <span className="max-w-[16rem] truncate">{c.label}</span>
      {c.status && <span className="opacity-75">· {EVIDENCE_LABEL[c.status]}</span>}
      {href && <Icon name="ext" size={11} />}
    </>
  );
  return href ? (
    <a href={href} target="_blank" rel="noopener noreferrer" className={`badge ${cls} hover:underline`} title={`${c.ref} — ${c.label}`}>{inner}</a>
  ) : (
    <span className={`badge ${cls}`} title={c.ref}>{inner}</span>
  );
}
