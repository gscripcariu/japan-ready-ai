"use client";
import { Empty, Icon, Kpi, Meter, Panel, Ring, StageBadge, TierBadge } from "@/components/ui";
import { CHANNEL_LABEL, placeholdersIn, shortName } from "@/lib/format";
import { isActive } from "@/lib/useJobWorkspace";
import { EV_COLOR, EvidenceBar, scoreOf, type Ctx } from "./shared";

export function OverviewTab({ ctx }: { ctx: Ctx }) {
  const { ws, go } = ctx;
  const active = isActive(ws.job.status);
  const intel = ws.products.map((p) => p.intel).filter(Boolean);
  const avgReady = intel.length ? Math.round(intel.reduce((n, i) => n + (i?.readiness_score ?? 0), 0) / intel.length) : null;
  const dossiers = ws.prospects.filter((p) => p.dossier).length;
  const qa = ws.qa;
  const claims = qa ? qa.verified_claims + qa.inferred_claims + qa.unknown_claims + qa.rejected_claims : 0;
  const proposals = ws.prospects.filter((p) => p.proposal);
  const ready = proposals.filter((p) => p.proposal && !placeholdersIn(p.proposal.subject_ja + p.proposal.body_ja).length && !p.proposal.language_issues.some((i) => i.level === "fail")).length;
  const approved = proposals.filter((p) => p.proposal && p.proposal.status !== "draft").length;
  const shortlistIds = ws.shortlist?.prospect_ids ?? [];
  const ranked = ws.prospects.filter((p) => p.match).slice(0, 6);
  const tasksDone = ws.tasks.filter((t) => t.status === "done").length;

  return (
    <div className="space-y-6">
      {active && ws.prospects.length === 0 && (
        <div className="panel flex flex-col items-start gap-3 p-5 sm:flex-row sm:items-center sm:justify-between">
          <div className="flex items-center gap-3">
            <span className="grid h-10 w-10 place-items-center rounded-full bg-[var(--ai-soft)] text-[var(--ai)]"><Icon name="bolt" size={18} /></span>
            <div>
              <div className="font-semibold">The agents are working</div>
              <div className="text-sm text-[var(--ink-2)]">Results appear here as each agent finishes — watch them live in the console.</div>
            </div>
          </div>
          <button className="btn btn-primary" onClick={() => go("agents")}>Open live console <Icon name="arrow" /></button>
        </div>
      )}

      <div className="grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-6">
        <Kpi label="Japan readiness" value={avgReady ?? "—"} sub={avgReady != null ? `avg of ${intel.length} product${intel.length === 1 ? "" : "s"} · /100` : "pending"} tone={avgReady == null ? "ink" : avgReady >= 70 ? "matcha" : avgReady >= 50 ? "ochre" : "shu"} />
        <Kpi label="Prospects" value={ws.prospects.length} sub={`${dossiers} researched in depth`} />
        <Kpi label="Verified claims" value={qa?.verified_claims ?? "—"} sub={qa ? `of ${claims} claims · ${qa.rejected_claims} rejected` : "after QA"} tone="matcha" />
        <Kpi label="Shortlisted" value={shortlistIds.length || "—"} sub={ws.shortlist ? "best-ranked buyers" : "pending"} />
        <Kpi label="Proposals" value={proposals.length || "—"} sub={proposals.length ? `${ready} ready to approve · ${approved} approved` : "pending"} tone={ready ? "shu" : "ink"} />
        <Kpi label="Agent tasks" value={`${tasksDone}/${ws.tasks.length}`} sub={ws.job.progress.failed ? `${ws.job.progress.failed} failed` : active ? "running" : "all finished"} tone="ai" />
      </div>

      <div className="grid min-w-0 gap-6 lg:grid-cols-[minmax(0,1.6fr)_minmax(0,1fr)]">
        <div className="min-w-0 space-y-6">
          <Panel eyebrow="Buyers" title="Shortlist & ranking" right={<button className="btn btn-sm" onClick={() => go("buyers")}>All buyers <Icon name="arrow" /></button>}>
            {ranked.length === 0 ? (
              <Empty title="No ranked buyers yet" icon="users">Buyer discovery and matchmaking run after the product analysis.</Empty>
            ) : (
              <ol className="divide-y divide-[var(--line)]">
                {ranked.map((p, i) => {
                  const s = scoreOf(p) ?? 0;
                  const short = shortlistIds.includes(p.candidate.id);
                  return (
                    <li key={p.candidate.id}>
                      <button className="-mx-2 flex w-[calc(100%+1rem)] items-center gap-3 rounded-md px-2 py-3 text-left hover:bg-[var(--paper-2)]"
                        onClick={() => go("buyers", { p: p.candidate.id })} aria-label={`Open dossier for ${p.candidate.name}`}>
                        <span className={`font-display num grid h-8 w-8 shrink-0 place-items-center rounded-full text-[14px] ${short ? "bg-[var(--ink)] text-[var(--paper)]" : "bg-[var(--paper-2)] text-[var(--ink-2)]"}`}>{i + 1}</span>
                        <span className="min-w-0 flex-1">
                          <span className="flex flex-wrap items-center gap-1.5">
                            <span className="truncate font-medium">{shortName(p.candidate.name)}</span>
                            {p.match && <TierBadge tier={p.match.tier} />}
                            {short && <span className="badge b-ink">Shortlisted</span>}
                          </span>
                          <span className="mt-0.5 block truncate text-[12.5px] text-[var(--ink-2)]">
                            {CHANNEL_LABEL[p.candidate.channel_type]}{p.candidate.location ? ` · ${p.candidate.location}` : ""} · <StageText stage={p.stage} />
                          </span>
                        </span>
                        <span className="hidden w-28 shrink-0 sm:block"><EvidenceBar counts={countsOf(p)} /></span>
                        <span className="w-14 shrink-0 text-right">
                          <span className="font-display num text-[20px]">{s.toFixed(0)}</span>
                          <span className="block text-[10.5px] text-[var(--ink-3)]">score</span>
                        </span>
                      </button>
                    </li>
                  );
                })}
              </ol>
            )}
            {ws.shortlist?.rationale && <p className="mt-3 border-t border-[var(--line)] pt-3 text-[13px] text-[var(--ink-2)]">{ws.shortlist.rationale}</p>}
          </Panel>

          <Panel eyebrow="What to do next" title="Next actions">
            {ws.next_actions.length === 0 ? (
              <Empty title="Next actions appear after quality assurance" />
            ) : (
              <ol className="space-y-2.5">
                {[...ws.next_actions].sort((a, b) => a.priority - b.priority).map((a, i) => (
                  <li key={i} className="flex items-start gap-3 rounded-lg border border-[var(--line)] bg-[var(--card)] px-3.5 py-3">
                    <span className={`num mt-0.5 shrink-0 rounded px-1.5 py-0.5 text-[11px] font-bold ${a.priority === 1 ? "bg-[var(--shu)] text-white" : a.priority === 2 ? "bg-[var(--ochre-soft)] text-[var(--ochre)]" : "bg-[var(--paper-2)] text-[var(--ink-2)]"}`}>P{a.priority}</span>
                    <div className="min-w-0 flex-1 text-[14px] leading-snug">
                      {a.action}
                      <div className="mt-1 flex flex-wrap items-center gap-2 text-[12px] text-[var(--ink-3)]">
                        <span>Owner: <span className="font-medium text-[var(--ink-2)]">{a.owner === "ai" ? "AI agents" : a.owner === "buyer" ? "Buyer" : "You"}</span></span>
                        {a.related_prospect_id && (
                          <button className="link" onClick={() => go("buyers", { p: a.related_prospect_id ?? null })}>
                            {shortName(ws.prospects.find((p) => p.candidate.id === a.related_prospect_id)?.candidate.name ?? "prospect")}
                          </button>
                        )}
                      </div>
                    </div>
                  </li>
                ))}
              </ol>
            )}
          </Panel>
        </div>

        <div className="min-w-0 space-y-6">
          <Panel eyebrow="Products" title="Readiness for Japan" right={<button className="btn btn-sm" onClick={() => go("products")}>Details <Icon name="arrow" /></button>}>
            {ws.products.length === 0 ? (
              <Empty title="Products appear after intake" />
            ) : (
              <ul className="space-y-4">
                {ws.products.map((p) => (
                  <li key={p.key}>
                    <button className="-m-2 flex w-[calc(100%+1rem)] items-start gap-4 rounded-md p-2 text-left hover:bg-[var(--paper-2)]" onClick={() => go("products", { product: p.key })}>
                      {p.intel ? <Ring value={p.intel.readiness_score} label={`${p.input.name} readiness`} size={58} /> : <span className="grid h-[58px] w-[58px] place-items-center rounded-full border border-dashed border-[var(--line-2)] text-[11px] text-[var(--ink-3)]">…</span>}
                      <span className="min-w-0 flex-1">
                        <span className="block font-medium leading-snug">{p.input.name}</span>
                        <span className="mt-1 block text-[12.5px] text-[var(--ink-2)]">
                          {p.intel ? `${p.intel.readiness_gaps.length} gaps · ${p.regulatory?.items.filter((x) => x.priority === "blocker").length ?? 0} regulatory blockers` : "Analysing…"}
                        </span>
                        {p.pricing && <span className="mt-1 block text-[12.5px] text-[var(--ink-2)]">Shelf ≈ <span className="num font-semibold text-[var(--ink)]">¥{Math.round(p.pricing.shelf_price_jpy).toLocaleString("en-US")}</span> <span className="text-[var(--ink-3)]">(estimate)</span></span>}
                      </span>
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </Panel>

          <Panel eyebrow="Quality assurance" title="Evidence & checks"
            right={qa && <span className={`badge ${qa.overall === "pass" ? "b-verified" : qa.overall === "fail" ? "b-rejected" : "b-inferred"}`}>{qa.overall === "pass_with_flags" ? "Pass with flags" : qa.overall === "pass" ? "Pass" : "Fail"}</span>}>
            {!qa ? (
              <Empty title="QA runs after every other agent" icon="shield" />
            ) : (
              <>
                <div className="space-y-2">
                  {([
                    ["verified", "Verified by source", qa.verified_claims],
                    ["inferred", "AI inference", qa.inferred_claims],
                    ["unknown", "Needs verification", qa.unknown_claims],
                    ["rejected", "Rejected by QA", qa.rejected_claims],
                  ] as const).map(([k, l, n]) => (
                    <div key={k} className="grid grid-cols-[1fr_auto] items-center gap-x-3 gap-y-1 text-[13px]">
                      <span className="flex items-center gap-2"><span className="h-2 w-2 rounded-full" style={{ background: EV_COLOR[k] }} />{l}</span>
                      <span className="num font-semibold">{n}</span>
                      <div className="col-span-2"><Meter value={n} max={Math.max(1, claims)} tone={EV_COLOR[k]} label={l} height={4} /></div>
                    </div>
                  ))}
                </div>
                <ul className="mt-4 space-y-2 border-t border-[var(--line)] pt-4">
                  {qa.checks.map((c, i) => (
                    <li key={i} className="flex items-start gap-2.5 text-[13px]">
                      <span className={`mt-0.5 grid h-4 w-4 shrink-0 place-items-center rounded-full ${c.result === "pass" ? "bg-[var(--matcha)]" : c.result === "fail" ? "bg-[var(--shu)]" : "bg-[var(--ochre)]"} text-white`}>
                        <Icon name={c.result === "pass" ? "check" : "alert"} size={10} />
                      </span>
                      <span className="min-w-0"><span className="font-mono text-[11.5px] text-[var(--ink-3)]">{c.target}</span><br />{c.reason}</span>
                    </li>
                  ))}
                </ul>
              </>
            )}
          </Panel>
        </div>
      </div>
    </div>
  );
}

function countsOf(p: Parameters<typeof scoreOf>[0]) {
  const c = { verified: 0, inferred: 0, unknown: 0, rejected: 0 };
  for (const e of p.dossier?.evidence ?? []) c[e.status]++;
  return c;
}

function StageText({ stage }: { stage: Parameters<typeof StageBadge>[0]["stage"] }) {
  return <span>{stage.replace("_", " ")}</span>;
}
