"use client";
import type { ReadonlyURLSearchParams } from "next/navigation";
import type { Source } from "@/lib/useJobWorkspace";
import type { ProspectView, VerificationStatus, Workspace } from "@/lib/types";

export type TabKey = "overview" | "agents" | "products" | "buyers" | "proposals" | "followup" | "copilot" | "report";

export interface Ctx {
  ws: Workspace;
  jobId: string;
  source: Source;
  go: (tab: TabKey, extra?: Record<string, string | null>) => void;
  params: ReadonlyURLSearchParams;
  setParam: (k: string, v: string | null) => void;
  update: (fn: (ws: Workspace) => Workspace) => void;
  refresh: () => Promise<void>;
}

export const WEIGHTS = [
  { key: "product_category_fit", letter: "P", label: "Product category fit", w: 0.25 },
  { key: "channel_compatibility", letter: "C", label: "Channel compatibility", w: 0.2 },
  { key: "market_positioning", letter: "M", label: "Market positioning", w: 0.2 },
  { key: "distribution_capability", letter: "D", label: "Distribution capability", w: 0.15 },
  { key: "regional_relevance", letter: "R", label: "Regional relevance", w: 0.1 },
  { key: "evidence_quality", letter: "E", label: "Evidence quality (computed in code)", w: 0.1 },
] as const;

export function evidenceCounts(p: ProspectView): Record<VerificationStatus, number> {
  const c: Record<VerificationStatus, number> = { verified: 0, inferred: 0, unknown: 0, rejected: 0 };
  for (const e of p.dossier?.evidence ?? []) c[e.status]++;
  return c;
}

export const scoreOf = (p: ProspectView) => p.adjusted_score ?? p.match?.score ?? null;

export const EV_COLOR: Record<VerificationStatus, string> = {
  verified: "var(--matcha)",
  inferred: "var(--ochre)",
  unknown: "var(--ai)",
  rejected: "var(--shu)",
};

export function EvidenceBar({ counts, height = 6 }: { counts: Record<VerificationStatus, number>; height?: number }) {
  const total = counts.verified + counts.inferred + counts.unknown + counts.rejected;
  if (!total) return <div className="w-full rounded-full bg-[var(--paper-3)]" style={{ height }} aria-label="No evidence yet" role="img" />;
  const label = `${counts.verified} verified, ${counts.inferred} AI inference, ${counts.unknown} need verification, ${counts.rejected} rejected`;
  return (
    <div className="flex w-full gap-[2px] overflow-hidden rounded-full" style={{ height }} role="img" aria-label={label} title={label}>
      {(Object.keys(counts) as VerificationStatus[]).map((k) =>
        counts[k] ? <div key={k} style={{ flex: counts[k], background: EV_COLOR[k] }} /> : null,
      )}
    </div>
  );
}
