"use client";
import Link from "next/link";
import { useEffect, useState } from "react";
import { Banner, Panel, ScoreBar, TierBadge } from "@/components/ui";
import { useRun } from "@/components/useRun";
import { loadRanking, reportUrl, withRun } from "@/lib/api";
import type { RankingRow } from "@/lib/types";

const AGENTS: [string, string][] = [
  ["product_analyst", "Product Analyst"], ["market_researcher", "Market Researcher"],
  ["buyer_discovery", "Buyer Discovery"], ["buyer_intelligence", "Buyer Intelligence"],
  ["matchmaking", "Matchmaking"], ["localization", "Japanese Localization"], ["quality_assurance", "Quality Assurance"],
];

export default function Dashboard() {
  const data = useRun();
  const [ranking, setRanking] = useState<RankingRow[] | null>(null);
  const runId = data?.run.id;
  const ready = data?.source === "api" && data.run.status === "completed";
  useEffect(() => {
    if (ready && runId) loadRanking(runId).then(setRanking);
  }, [ready, runId]);

  if (!data) return <p className="text-sm text-[var(--ink-2)]" role="status">Loading…</p>;
  const { run, project, source, apiError } = data;
  // A run still "running" 10 minutes after creation was interrupted (e.g. the tab was closed on serverless hosting).
  const stale = run.status === "running" && Date.now() - new Date(run.created_at).getTime() > 10 * 60 * 1000;
  const running = run.status === "running" && !stale;
  const intel = run.product_intelligence[0];
  const qualified = run.matches.filter((m) => m.tier !== "review").length;
  const qa = run.qa;
  const totalClaims = qa ? qa.verified_claims + qa.inferred_claims + qa.unknown_claims + qa.rejected_claims : 0;
  const coverage = totalClaims ? Math.round((100 * (qa?.verified_claims ?? 0)) / totalClaims) : 0;
  const proposalFor = Object.fromEntries(run.proposals.map((p) => [p.prospect_id, p.id]));
  const done = new Set(run.steps.map((s) => s.agent));
  const tokens = run.telemetry.reduce((n, c) => n + (c.prompt_tokens ?? 0) + (c.completion_tokens ?? 0), 0);
  const adjusted = ranking?.some((r) => r.real_outcomes.length) ? ranking : null;

  return (
    <div>
      {apiError && <p className="mb-3 text-sm text-[var(--shu)]">{apiError} Showing the offline demo instead.</p>}
      <Banner mode={run.mode} source={source} illustrative={project?.company.is_illustrative} />
      <div className="mb-6 flex flex-wrap items-end justify-between gap-4">
        <div>
          <div className="eyebrow">Project dashboard</div>
          <h1 className="mt-1 text-3xl font-semibold">{project?.company.name ?? "Demo company"}</h1>
          <p className="mt-1 text-sm text-[var(--ink-2)]">
            {intel?.product_name ?? project?.company.products[0]?.name} · {run.mode} mode · status{" "}
            <strong>{run.status}</strong>
          </p>
        </div>
        {!running && (
          <a className="btn btn-ghost" href={reportUrl(run, source)} target="_blank" rel="noreferrer" download>
            Export report (.md)
          </a>
        )}
      </div>

      {stale && (
        <div className="mb-6 rounded border border-[var(--shu)] bg-[#fbf0ec] p-4 text-sm" role="alert">
          <strong>This analysis was interrupted</strong> before it finished (the page may have been closed while it ran).{" "}
          <a className="underline" href="/onboarding">Start a new analysis</a> and keep the dashboard open until it completes.
        </div>
      )}

      {run.status === "failed" && (
        <div className="mb-6 rounded border border-[var(--shu)] bg-[#fbf0ec] p-4 text-sm" role="alert">
          <strong>The analysis stopped:</strong> {run.error}
        </div>
      )}

      {running && (
        <Panel eyebrow="Agents at work" title={`Step ${Math.min(done.size + 1, AGENTS.length)} of ${AGENTS.length}`}>
          <ol className="grid gap-2 text-sm sm:grid-cols-2 lg:grid-cols-4" aria-live="polite">
            {AGENTS.map(([key, label], i) => {
              const state = done.has(key) ? "done" : i === done.size ? "active" : "waiting";
              return (
                <li key={key} className="flex items-center gap-2">
                  <span className={`h-2.5 w-2.5 rounded-full ${state === "done" ? "bg-[var(--matcha)]" :
                    state === "active" ? "animate-pulse bg-[var(--shu)]" : "bg-[var(--line)]"}`} />
                  <span className={state === "waiting" ? "text-[var(--ink-2)]" : ""}>{label}</span>
                </li>
              );
            })}
          </ol>
          <p className="mt-4 text-xs text-[var(--ink-2)]">Live research takes 1–3 minutes. This page updates by itself.</p>
        </Panel>
      )}

      {!running && (
        <>
          <div className="mb-6 grid grid-cols-2 gap-4 md:grid-cols-4">
            {[
              ["Companies researched", run.dossiers.length],
              ["Qualified prospects", qualified],
              ["Proposals prepared", run.proposals.length],
              ["Verified-claim share", `${coverage}%`],
            ].map(([label, value]) => (
              <div key={label as string} className="panel p-4">
                <div className="eyebrow">{label}</div>
                <div className="mt-2 text-3xl font-semibold">{value}</div>
              </div>
            ))}
          </div>

          <div className="grid gap-6 lg:grid-cols-3">
            <div className="space-y-6 lg:col-span-2">
              <Panel eyebrow="Buyer intelligence pipeline" title="Ranked prospects"
                     right={<span className="hidden text-xs text-[var(--ink-2)] sm:block">Internal prioritisation, not purchase probability</span>}>
                {run.matches.length === 0 && <p className="text-sm text-[var(--ink-2)]">No prospects scored yet.</p>}
                <ol className="divide-y divide-[var(--line)]">
                  {run.matches.map((m, i) => (
                    <li key={m.prospect_id} className="py-3">
                      <div className="flex items-center justify-between gap-3">
                        <div className="min-w-0">
                          <span className="mr-2 text-[var(--ink-2)]">{i + 1}.</span>
                          <Link href={withRun(`/prospect?id=${m.prospect_id}`, data)} className="font-medium hover:text-[var(--shu)]">{m.prospect_name}</Link>
                          <div className="mt-1 truncate text-xs text-[var(--ink-2)]">{m.rationale}</div>
                        </div>
                        <div className="flex shrink-0 items-center gap-3">
                          <TierBadge tier={m.tier} />
                          <span className="w-14 text-right text-lg font-semibold">{m.score}</span>
                        </div>
                      </div>
                      <div className="mt-2 flex items-center gap-3">
                        <ScoreBar value={m.score} />
                        {proposalFor[m.prospect_id] && (
                          <Link href={withRun(`/proposal?id=${proposalFor[m.prospect_id]}`, data)} className="shrink-0 text-xs text-[var(--shu)] underline">
                            Japanese proposal →
                          </Link>
                        )}
                      </div>
                    </li>
                  ))}
                </ol>
              </Panel>

              {adjusted && (
                <Panel eyebrow="Learning loop" title="Ranking after real buyer responses">
                  <table className="w-full text-sm">
                    <thead className="text-left text-xs text-[var(--ink-2)]">
                      <tr><th className="py-1">Prospect</th><th>Model</th><th>Adjusted</th><th>Real outcomes</th></tr>
                    </thead>
                    <tbody>
                      {adjusted.map((r) => (
                        <tr key={r.prospect_id} className="border-t border-[var(--line)]">
                          <td className="py-2">{r.prospect_name}</td><td>{r.model_score}</td>
                          <td className="font-semibold">{r.adjusted_score}</td>
                          <td className="text-xs">{r.real_outcomes.join(", ") || "—"}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </Panel>
              )}

              {intel && (
                <Panel eyebrow="Product intelligence" title={`Japan-readiness: ${intel.readiness_score}/100`}>
                  <p className="mb-4 text-sm">{intel.japan_positioning}</p>
                  <div className="grid gap-4 text-sm md:grid-cols-2">
                    <div>
                      <div className="eyebrow mb-2">Gaps to close</div>
                      <ul className="list-disc space-y-1 pl-5">{intel.readiness_gaps.map((g) => <li key={g}>{g}</li>)}</ul>
                    </div>
                    <div>
                      <div className="eyebrow mb-2">Regulatory topics — human verification</div>
                      <ul className="list-disc space-y-1 pl-5">{intel.regulatory_flags.map((f) => <li key={f.topic}>{f.topic}</li>)}</ul>
                    </div>
                  </div>
                </Panel>
              )}
            </div>

            <div className="space-y-6">
              <Panel eyebrow="Agent trace" title="Workflow">
                <ol className="space-y-3 text-sm">
                  {run.steps.map((s) => (
                    <li key={s.agent} className="flex gap-3">
                      <span className={`mt-1 h-2.5 w-2.5 shrink-0 rounded-full ${s.status === "ok" ? "bg-[var(--matcha)]" : "bg-[var(--shu)]"}`} />
                      <div>
                        <div className="font-medium">{AGENTS.find(([k]) => k === s.agent)?.[1] ?? s.agent}{" "}
                          <span className="text-xs text-[var(--ink-2)]">{s.duration_ms} ms</span></div>
                        <div className="text-xs text-[var(--ink-2)]">{s.detail}</div>
                      </div>
                    </li>
                  ))}
                </ol>
              </Panel>

              {qa && (
                <Panel eyebrow="Evidence verification" title={`QA: ${qa.overall.replaceAll("_", " ")}`}>
                  <div className="grid grid-cols-2 gap-2 text-sm">
                    <span className="badge b-verified">Verified {qa.verified_claims}</span>
                    <span className="badge b-inferred">Inferred {qa.inferred_claims}</span>
                    <span className="badge b-unknown">Needs check {qa.unknown_claims}</span>
                    <span className="badge b-rejected">Rejected {qa.rejected_claims}</span>
                  </div>
                </Panel>
              )}

              <Panel eyebrow="Sales intelligence" title="Next actions">
                <ol className="space-y-2 text-sm">
                  {run.next_actions.map((a) => (
                    <li key={a.action} className="flex gap-2">
                      <span className="font-semibold text-[var(--shu)]">P{a.priority}</span><span>{a.action}</span>
                    </li>
                  ))}
                </ol>
              </Panel>

              <Panel eyebrow="Technology" title="Fireworks inference">
                <dl className="grid grid-cols-2 gap-y-1 text-sm">
                  <dt className="text-[var(--ink-2)]">Model calls</dt><dd>{run.telemetry.length}</dd>
                  <dt className="text-[var(--ink-2)]">Mode</dt><dd>{run.mode}</dd>
                  <dt className="text-[var(--ink-2)]">Tokens</dt><dd>{tokens ? tokens.toLocaleString() : "— (mock)"}</dd>
                  <dt className="text-[var(--ink-2)]">Model</dt>
                  <dd className="truncate" title={run.telemetry.find((c) => c.model)?.model}>
                    {run.telemetry.find((c) => c.model)?.model?.split("/").pop() ?? "—"}
                  </dd>
                </dl>
                <p className="mt-3 text-xs text-[var(--ink-2)]">
                  Every answer is validated against a JSON schema. Built with Claude Code through Fireworks Nexus.
                </p>
              </Panel>
            </div>
          </div>
        </>
      )}
    </div>
  );
}
