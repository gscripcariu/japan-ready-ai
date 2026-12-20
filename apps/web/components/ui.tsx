import Link from "next/link";
import type { ReactNode } from "react";
import type { Status } from "@/lib/types";

const LABEL: Record<Status, string> = {
  verified: "Verified", inferred: "AI inference", unknown: "Needs verification", rejected: "Rejected by QA",
};

export function StatusBadge({ status }: { status: Status }) {
  return <span className={`badge b-${status}`}>{LABEL[status]}</span>;
}

export function TierBadge({ tier }: { tier: string }) {
  const cls = tier === "high" ? "b-verified" : tier === "medium" ? "b-inferred" : "b-unknown";
  return <span className={`badge ${cls}`}>{tier === "review" ? "Review" : `${tier} fit`}</span>;
}

export function ScoreBar({ value }: { value: number }) {
  return (
    <div className="h-1.5 w-full rounded bg-[var(--paper-2)]" aria-label={`score ${value} of 100`}>
      <div className="h-1.5 rounded bg-[var(--ink)]" style={{ width: `${Math.max(0, Math.min(100, value))}%` }} />
    </div>
  );
}

export function Panel({ title, eyebrow, children, right }: { title?: string; eyebrow?: string; children: ReactNode; right?: ReactNode }) {
  return (
    <section className="panel p-5">
      {(title || eyebrow) && (
        <header className="mb-4 flex items-start justify-between gap-4">
          <div>
            {eyebrow && <div className="eyebrow">{eyebrow}</div>}
            {title && <h2 className="mt-1 text-lg font-semibold">{title}</h2>}
          </div>
          {right}
        </header>
      )}
      {children}
    </section>
  );
}

export function Banner({ mode, source, illustrative }: { mode: string; source: string; illustrative?: boolean }) {
  if (mode === "live" && !illustrative && source === "api") return null;
  return (
    <div className="mb-6 rounded border border-[var(--shu)] bg-[#fbf0ec] px-4 py-3 text-sm">
      <strong className="text-[var(--shu)]">Illustrative demo data.</strong>{" "}
      {source === "offline-demo" ? "Showing the bundled offline demo (no API connected). " : ""}
      {mode === "mock" ? "Mock mode: prospects and sources are placeholders — do not contact or cite them. " : ""}
      Switch to live mode to research real companies.
    </div>
  );
}

export function Nav() {
  return (
    <nav className="border-b border-[var(--line)] bg-[var(--paper)]/95 backdrop-blur">
      <div className="mx-auto flex max-w-6xl items-center justify-between gap-3 px-4 py-3 sm:px-6 sm:py-4">
        <Link href="/" className="flex items-center gap-3">
          <span className="grid h-8 w-8 place-items-center rounded-full bg-[var(--shu)] text-sm font-bold text-white">J</span>
          <span>
            <span className="block whitespace-nowrap font-semibold leading-tight">Japan-Ready AI</span>
            <span className="hidden text-xs text-[var(--ink-2)] sm:block">From Romanian products to Japanese markets</span>
          </span>
        </Link>
        <div className="flex gap-2 text-sm">
          <Link className="btn btn-ghost hidden border-transparent sm:inline-flex" href="/">Dashboard</Link>
          <Link className="btn btn-primary whitespace-nowrap" href="/onboarding">New company</Link>
        </div>
      </div>
    </nav>
  );
}
