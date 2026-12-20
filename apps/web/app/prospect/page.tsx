"use client";
import Link from "next/link";
import { Banner, Panel, ScoreBar, StatusBadge, TierBadge } from "@/components/ui";
import { useQueryParam, useRun } from "@/components/useRun";
import { withRun } from "@/lib/api";

const FACTORS: [string, string, number][] = [
  ["product_category_fit", "P · Product-category fit", 25],
  ["channel_compatibility", "C · Channel compatibility", 20],
  ["market_positioning", "M · Market positioning", 20],
  ["distribution_capability", "D · Distribution capability", 15],
  ["regional_relevance", "R · Regional relevance", 10],
  ["evidence_quality", "E · Evidence quality (computed, not AI-rated)", 10],
];

export default function ProspectPage() {
  const id = useQueryParam("id");
  const data = useRun();
  if (!data) return <p className="text-sm">Loading…</p>;
  const { run, source, project } = data;
  const dossier = run.dossiers.find((d) => d.prospect.id === id);
  const match = run.matches.find((m) => m.prospect_id === id);
  const proposal = run.proposals.find((p) => p.prospect_id === id);
  if (!dossier || !match) return <p>Prospect not found. <Link href="/" className="underline">Back</Link></p>;
  const p = dossier.prospect;

  return (
    <div>
      <Banner mode={run.mode} source={source} illustrative={project?.company.is_illustrative} />
      <Link href={withRun("/", data)} className="text-sm text-[var(--ink-2)] hover:text-[var(--shu)]">← Pipeline</Link>
      <div className="mb-6 mt-2 flex flex-wrap items-end justify-between gap-4">
        <div>
          <div className="eyebrow">Prospect dossier · {p.channel_type.replaceAll("_", " ")} · {p.location ?? "location unknown"}</div>
          <h1 className="mt-1 text-3xl font-semibold">{p.name}</h1>
          {p.website ? (
            <a href={p.website} target="_blank" rel="noreferrer" className="text-sm text-[var(--ai)] underline">{p.website}</a>
          ) : (
            <span className="text-sm text-[var(--ink-2)]">No website — {p.is_illustrative ? "illustrative prospect" : "unknown"}</span>
          )}
        </div>
        <div className="flex items-center gap-3">
          <TierBadge tier={match.tier} /><span className="text-4xl font-semibold">{match.score}</span>
        </div>
      </div>

      <div className="grid gap-6 lg:grid-cols-5">
        <div className="space-y-6 lg:col-span-3">
          <Panel eyebrow="Evidence trail" title="What we know — and how we know it">
            <p className="mb-4 text-sm text-[var(--ink-2)]">{dossier.summary}</p>
            <ul className="space-y-3">
              {dossier.evidence.map((e) => (
                <li key={e.id} className="rounded border border-[var(--line)] bg-white p-3 text-sm">
                  <div className="flex items-start justify-between gap-3">
                    <span>{e.claim}</span><StatusBadge status={e.status} />
                  </div>
                  {e.excerpt && <blockquote className="jp mt-2 border-l-2 border-[var(--line)] pl-3 text-xs text-[var(--ink-2)]">“{e.excerpt}”</blockquote>}
                  <div className="mt-1 text-xs text-[var(--ink-2)]">
                    {e.source_url && <a className="underline" href={e.source_url} target="_blank" rel="noreferrer">{e.source_title || e.source_url}</a>}
                    {e.note && <span className="ml-2 italic">{e.note}</span>}
                  </div>
                </li>
              ))}
            </ul>
          </Panel>
          <Panel eyebrow="Open questions" title="Requires human verification">
            <ul className="list-disc space-y-1 pl-5 text-sm">{dossier.unknowns.map((u) => <li key={u}>{u}</li>)}</ul>
          </Panel>
        </div>

        <div className="space-y-6 lg:col-span-2">
          <Panel eyebrow="Buyer-product fit" title="Score breakdown">
            <p className="mb-4 font-mono text-xs">S = 0.25P + 0.20C + 0.20M + 0.15D + 0.10R + 0.10E</p>
            <ul className="space-y-4 text-sm">
              {FACTORS.map(([key, label, w]) => {
                const f = match.factors[key as keyof typeof match.factors];
                return (
                  <li key={key}>
                    <div className="flex justify-between"><span>{label}</span><span className="font-semibold">{f.score} <span className="text-xs font-normal text-[var(--ink-2)]">×{w}%</span></span></div>
                    <ScoreBar value={f.score} />
                    <div className="mt-1 text-xs text-[var(--ink-2)]">{f.rationale}</div>
                  </li>
                );
              })}
            </ul>
            <p className="mt-4 text-xs text-[var(--ink-2)]">{match.disclaimer}</p>
          </Panel>
          {proposal && (
            <Link href={withRun(`/proposal?id=${proposal.id}`, data)} className="btn btn-primary w-full justify-center">Open Japanese proposal →</Link>
          )}
        </div>
      </div>
    </div>
  );
}
