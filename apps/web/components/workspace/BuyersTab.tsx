"use client";
import { useState } from "react";
import { Drawer, Empty, ExternalLink, Icon, Meter, Panel, SegmentedControl, StageBadge, StatusBadge, TierBadge } from "@/components/ui";
import { CHANNEL_LABEL, STAGES, hostOf, initials, shortName } from "@/lib/format";
import type { ProspectView } from "@/lib/types";
import { EvidenceBar, WEIGHTS, evidenceCounts, scoreOf, type Ctx } from "./shared";

type View = "board" | "table";

export function BuyersTab({ ctx }: { ctx: Ctx }) {
  const { ws, params, setParam } = ctx;
  const [view, setView] = useState<View>("board");
  const selectedId = params.get("p");
  const selected = ws.prospects.find((p) => p.candidate.id === selectedId) ?? null;
  const open = (id: string | null) => setParam("p", id);

  if (ws.prospects.length === 0) {
    return <Empty title="No buyers yet" icon="users">Buyer Discovery runs once the primary product has been analysed.</Empty>;
  }
  const shortlist = new Set(ws.shortlist?.prospect_ids ?? []);
  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="max-w-2xl text-[13.5px] text-[var(--ink-2)]">
          {ws.prospects.length} prospects ranked by an internal fit score. Open a card to see every claim, its evidence label and its source.
        </p>
        <SegmentedControl<View> label="Buyer view" value={view} onChange={setView}
          options={[{ value: "board", label: <><Icon name="grid" /> Pipeline</> }, { value: "table", label: <><Icon name="list" /> Ranking</> }]} />
      </div>

      {view === "board" ? (
        <div className="sm:-mx-6 sm:overflow-x-auto sm:px-6 sm:pb-2">
          <div className="flex flex-col gap-3 sm:min-w-max sm:flex-row">
            {STAGES.map((s) => {
              const items = ws.prospects.filter((p) => p.stage === s.key);
              return (
                <section key={s.key} aria-label={`${s.label}: ${items.length}`} className={`w-full shrink-0 flex-col rounded-lg border border-[var(--line)] sm:w-[248px] ${items.length ? "flex bg-[var(--paper-2)]" : "hidden bg-[color-mix(in_srgb,var(--paper-2)_45%,transparent)] sm:flex"}`}>
                  <header className="flex items-center justify-between px-3 py-2.5">
                    <span className="text-[13px] font-semibold">{s.label} <span className="jp ml-1 text-[11.5px] font-normal text-[var(--ink-3)]">{s.ja}</span></span>
                    <span className="num rounded-full bg-[var(--card)] px-2 py-0.5 text-[11px] font-semibold text-[var(--ink-2)]">{items.length}</span>
                  </header>
                  <ul className="flex flex-col sm:min-h-[90px] gap-2 px-2 pb-2">
                    {items.map((p) => (
                      <li key={p.candidate.id}>
                        <button onClick={() => open(p.candidate.id)} className="w-full rounded-md border border-[var(--line)] bg-[var(--card)] p-3 text-left transition-shadow hover:border-[var(--ink-3)] hover:shadow-sm" aria-label={`Open dossier for ${p.candidate.name}`}>
                          <div className="flex items-start gap-2.5">
                            <span className="grid h-8 w-8 shrink-0 place-items-center rounded-md bg-[var(--paper-2)] text-[11px] font-bold text-[var(--ink-2)]">{initials(shortName(p.candidate.name).replace(/^Illustrative /, ""))}</span>
                            <span className="min-w-0 flex-1">
                              <span className="block text-[13px] font-semibold leading-snug">{shortName(p.candidate.name)}</span>
                              <span className="block truncate text-[11.5px] text-[var(--ink-3)]">{CHANNEL_LABEL[p.candidate.channel_type]}{p.candidate.location ? ` · ${p.candidate.location}` : ""}</span>
                            </span>
                            {scoreOf(p) != null && <span className="font-display num text-[18px] leading-none">{scoreOf(p)!.toFixed(0)}</span>}
                          </div>
                          <div className="mt-2.5"><EvidenceBar counts={evidenceCounts(p)} height={4} /></div>
                          <div className="mt-2 flex flex-wrap items-center gap-1">
                            {p.match && <TierBadge tier={p.match.tier} />}
                            {shortlist.has(p.candidate.id) && <span className="badge b-ink">Shortlist</span>}
                            {p.candidate.is_illustrative && <span className="badge b-neutral">Illustrative</span>}
                          </div>
                        </button>
                      </li>
                    ))}
                    {items.length === 0 && <li className="grid flex-1 place-items-center rounded-md border border-dashed border-[var(--line-2)] text-[11.5px] text-[var(--ink-3)]">—</li>}
                  </ul>
                </section>
              );
            })}
          </div>
        </div>
      ) : (
        <Panel pad={false}>
          <div className="overflow-x-auto">
            <table className="table min-w-[760px]">
              <thead>
                <tr><th className="w-10 pl-5">#</th><th>Prospect</th><th>Channel</th><th className="w-44">Fit score</th><th>Evidence</th><th>Stage</th><th className="pr-5" /></tr>
              </thead>
              <tbody>
                {ws.prospects.map((p, i) => {
                  const c = evidenceCounts(p);
                  const s = scoreOf(p);
                  return (
                    <tr key={p.candidate.id} className="cursor-pointer hover:bg-[var(--paper-2)]" onClick={() => open(p.candidate.id)}>
                      <td className="num pl-5 font-semibold text-[var(--ink-3)]">{i + 1}</td>
                      <td>
                        <div className="font-medium">{shortName(p.candidate.name)}</div>
                        <div className="text-[12px] text-[var(--ink-3)]">{p.candidate.location ?? "—"}{shortlist.has(p.candidate.id) ? " · shortlisted" : ""}</div>
                      </td>
                      <td className="text-[13px]">{CHANNEL_LABEL[p.candidate.channel_type]}</td>
                      <td>
                        {s != null ? (
                          <div className="flex items-center gap-2">
                            <span className="num w-9 font-semibold">{s.toFixed(1)}</span>
                            <div className="flex-1"><Meter value={s} label="Fit score" height={5} /></div>
                          </div>
                        ) : "—"}
                        {p.match && <div className="mt-1"><TierBadge tier={p.match.tier} /></div>}
                      </td>
                      <td className="text-[12px]">
                        <div className="w-28"><EvidenceBar counts={c} height={5} /></div>
                        <div className="mt-1 text-[var(--ink-3)]">{c.verified} verified · {c.unknown} open</div>
                      </td>
                      <td><StageBadge stage={p.stage} /></td>
                      <td className="pr-5 text-right">
                        <button className="btn btn-sm" onClick={(e) => { e.stopPropagation(); open(p.candidate.id); }}>Dossier</button>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
          <p className="border-t border-[var(--line)] px-5 py-3 text-[12px] text-[var(--ink-3)]">
            Fit score S = 0.25·P + 0.20·C + 0.20·M + 0.15·D + 0.10·R + 0.10·E — an internal prioritisation, not a probability that a company will buy.
          </p>
        </Panel>
      )}

      <Drawer open={!!selected} onClose={() => open(null)} title={selected ? shortName(selected.candidate.name) : ""}
        subtitle={selected && <span>{selected.candidate.name.split(" — ")[1] ?? CHANNEL_LABEL[selected.candidate.channel_type]}{selected.candidate.location ? ` · ${selected.candidate.location}` : ""}</span>}>
        {selected && <Dossier p={selected} ctx={ctx} />}
      </Drawer>
    </div>
  );
}

function Dossier({ p, ctx }: { p: ProspectView; ctx: Ctx }) {
  const d = p.dossier;
  const m = p.match;
  const evidence = d?.evidence ?? [];
  const order = { verified: 0, inferred: 1, unknown: 2, rejected: 3 } as const;
  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center gap-1.5">
        <StageBadge stage={p.stage} />
        {m && <TierBadge tier={m.tier} />}
        <span className="badge b-neutral">{CHANNEL_LABEL[p.candidate.channel_type]}</span>
        {p.candidate.is_illustrative && <span className="badge b-inferred">Illustrative — not a real company</span>}
        {p.candidate.website && <ExternalLink href={p.candidate.website} className="link text-[13px]">{hostOf(p.candidate.website)}</ExternalLink>}
      </div>

      {d ? <p className="text-[14px] leading-relaxed">{d.summary}</p> : <p className="text-[14px] text-[var(--ink-2)]">Not researched yet. {p.candidate.discovery_reason}</p>}

      {m && (
        <section aria-labelledby="fit-h">
          <div className="flex items-end justify-between gap-3">
            <h3 id="fit-h" className="eyebrow">Fit score breakdown</h3>
            <div className="text-right">
              <span className="font-display num text-[34px] leading-none">{m.score.toFixed(1)}</span>
              {p.adjusted_score != null && Math.abs(p.adjusted_score - m.score) > 0.05 && (
                <div className="text-[12px] text-[var(--ink-2)]">adjusted by real responses → <span className="num font-semibold">{p.adjusted_score.toFixed(1)}</span></div>
              )}
            </div>
          </div>
          <p className="mt-1 font-mono text-[11.5px] text-[var(--ink-3)]">S = 0.25P + 0.20C + 0.20M + 0.15D + 0.10R + 0.10E</p>
          <ul className="mt-3 space-y-3">
            {WEIGHTS.map((w) => {
              const f = m.factors[w.key];
              return (
                <li key={w.key}>
                  <div className="flex items-baseline justify-between gap-3 text-[13px]">
                    <span className="min-w-0"><span className="font-mono mr-1.5 inline-block w-4 font-bold text-[var(--shu)]">{w.letter}</span><span className="font-medium">{w.label}</span></span>
                    <span className="num shrink-0 text-[var(--ink-2)]">{f.score} × {w.w.toFixed(2)} = <span className="font-semibold text-[var(--ink)]">{(f.score * w.w).toFixed(1)}</span></span>
                  </div>
                  <div className="mt-1.5 flex h-2 overflow-hidden rounded-full bg-[var(--paper-3)]">
                    <div className="h-full rounded-full" style={{ width: `${f.score}%`, background: w.letter === "E" ? "var(--matcha)" : "var(--ink)" }} />
                  </div>
                  <p className="mt-1 text-[12px] leading-snug text-[var(--ink-3)]">{f.rationale}</p>
                </li>
              );
            })}
          </ul>
          <p className="mt-3 rounded-md bg-[var(--paper-2)] px-3 py-2 text-[12px] text-[var(--ink-2)]">{m.disclaimer}</p>
        </section>
      )}

      <section aria-labelledby="ev-h">
        <div className="flex items-center justify-between gap-3">
          <h3 id="ev-h" className="eyebrow">Evidence trail · {evidence.length} claims</h3>
          <div className="w-32"><EvidenceBar counts={evidenceCounts(p)} /></div>
        </div>
        {evidence.length === 0 ? <p className="mt-2 text-[13px] text-[var(--ink-3)]">No claims recorded.</p> : (
          <ol className="mt-3 space-y-2.5">
            {[...evidence].sort((a, b) => order[a.status] - order[b.status]).map((e) => (
              <li key={e.id} className={`rounded-lg border p-3.5 ${e.status === "rejected" ? "border-[color-mix(in_srgb,var(--shu)_35%,transparent)] bg-[var(--shu-soft)]" : "border-[var(--line)] bg-[var(--card)]"}`}>
                <div className="flex flex-wrap items-start justify-between gap-2">
                  <p className={`min-w-0 flex-1 text-[13.5px] font-medium leading-snug ${e.status === "rejected" ? "line-through decoration-[var(--shu)]" : ""}`}>{e.claim}</p>
                  <StatusBadge status={e.status} />
                </div>
                {e.excerpt && <blockquote className="mt-2 border-l-2 border-[var(--matcha)] pl-3 text-[12.5px] italic leading-relaxed text-[var(--ink-2)]">“{e.excerpt}”</blockquote>}
                <div className="mt-2 flex flex-wrap items-center gap-x-3 gap-y-1 text-[11.5px] text-[var(--ink-3)]">
                  {e.source_url ? <ExternalLink href={e.source_url}>{e.source_title || hostOf(e.source_url)}</ExternalLink> : <span>No source</span>}
                  <span>by {e.produced_by.replace(/_/g, " ")}</span>
                  {e.note && <span className="text-[var(--ochre)]">{e.note}</span>}
                </div>
              </li>
            ))}
          </ol>
        )}
        <p className="mt-2 text-[11.5px] text-[var(--ink-3)]">“Verified” means code found the excerpt on the fetched public page — never a model’s judgement.</p>
      </section>

      {d && (d.business_activities.length > 0 || d.portfolio_signals.length > 0) && (
        <section className="grid gap-4 sm:grid-cols-2">
          <div>
            <h3 className="eyebrow">Business activities</h3>
            <ul className="mt-2 space-y-1 text-[13px]">{d.business_activities.map((a) => <li key={a}>· {a}</li>)}</ul>
          </div>
          <div>
            <h3 className="eyebrow">Portfolio signals</h3>
            <div className="mt-2 flex flex-wrap gap-1.5">{d.portfolio_signals.map((s) => <span key={s} className="badge b-neutral">{s}</span>)}</div>
          </div>
        </section>
      )}

      {((d?.unknowns.length ?? 0) > 0 || (m?.missing_information.length ?? 0) > 0) && (
        <section className="rounded-lg border border-[color-mix(in_srgb,var(--ai)_30%,transparent)] bg-[var(--ai-soft)] p-4">
          <h3 className="eyebrow text-[var(--ai)]">Missing information — only a human or the buyer can answer</h3>
          <ul className="mt-2 space-y-1 text-[13px]">
            {Array.from(new Set([...(d?.unknowns ?? []), ...(m?.missing_information ?? [])])).map((u) => <li key={u} className="flex gap-2"><span className="text-[var(--ai)]">?</span>{u}</li>)}
          </ul>
        </section>
      )}

      <section className="text-[12.5px] text-[var(--ink-2)]">
        <h3 className="eyebrow">How we found them</h3>
        <p className="mt-1">{p.candidate.discovery_reason || "—"}</p>
        {p.candidate.discovery_source_url && <ExternalLink href={p.candidate.discovery_source_url}>Discovery source · {hostOf(p.candidate.discovery_source_url)}</ExternalLink>}
      </section>

      {p.responses.length > 0 && (
        <section>
          <h3 className="eyebrow">Real buyer responses</h3>
          <ul className="mt-2 space-y-1.5 text-[13px]">{p.responses.map((r, i) => <li key={i}><span className="badge b-neutral mr-2">{r.outcome.replace("_", " ")}</span>{r.notes}</li>)}</ul>
        </section>
      )}

      {p.proposal && (
        <button className="btn btn-primary w-full" onClick={() => ctx.go("proposals", { p: p.candidate.id })}>
          Open the Japanese proposal <Icon name="arrow" />
        </button>
      )}
    </div>
  );
}
