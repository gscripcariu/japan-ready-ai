"use client";
import Link from "next/link";
import { useEffect, useId, useRef, type ReactNode } from "react";
import { EVIDENCE_LABEL, TASK_LABEL, safeHttpUrl, stageLabel } from "@/lib/format";
import type { MatchTier, PipelineStage, TaskStatus, VerificationStatus } from "@/lib/types";

// ---------------------------------------------------------------------------
// Icons (inline, 16px, stroke = currentColor)
// ---------------------------------------------------------------------------
const PATHS: Record<string, ReactNode> = {
  arrow: <path d="M3 8h10M9 4l4 4-4 4" />,
  back: <path d="M13 8H3M7 4L3 8l4 4" />,
  plus: <path d="M8 3v10M3 8h10" />,
  x: <path d="M4 4l8 8M12 4l-8 8" />,
  check: <path d="M3 8.5l3 3 7-7" />,
  ext: <path d="M9 3h4v4M13 3L7 9M11 9.5V13H3V5h3.5" />,
  print: <path d="M4 6V2h8v4M4 12H2.5V7h11v5H12M4 10h8v4H4z" />,
  download: <path d="M8 2v8M4.5 6.5L8 10l3.5-3.5M3 13h10" />,
  spark: <path d="M8 1.5l1.6 4.9 4.9 1.6-4.9 1.6L8 14.5l-1.6-4.9L1.5 8l4.9-1.6z" />,
  globe: <><circle cx="8" cy="8" r="6" /><path d="M2 8h12M8 2c2 2 2 10 0 12M8 2c-2 2-2 10 0 12" /></>,
  doc: <path d="M4 1.5h5l3 3v10H4zM9 1.5v3h3M6 8h4M6 10.5h4" />,
  chat: <path d="M2.5 3h11v7.5H7L4 13v-2.5H2.5z" />,
  edit: <path d="M10.5 2.5l3 3L6 13H3v-3z" />,
  mail: <><rect x="2" y="3.5" width="12" height="9" rx="1" /><path d="M2.5 4l5.5 4.5L13.5 4" /></>,
  phone: <path d="M4 2h2.5l1 3-1.5 1a7 7 0 003.5 3.5l1-1.5 3 1V12a2 2 0 01-2 2A10 10 0 012 4a2 2 0 012-2z" />,
  box: <path d="M2 5l6-3 6 3v6l-6 3-6-3zM2 5l6 3 6-3M8 8v6" />,
  users: <><circle cx="6" cy="5.5" r="2.5" /><path d="M1.5 13.5c.5-2.5 2.3-4 4.5-4s4 1.5 4.5 4M11 3.2a2.5 2.5 0 010 4.6M12.5 9.8c1.2.6 1.9 1.9 2 3.7" /></>,
  flag: <path d="M3 14V2.5h8.5L10 5.5l1.5 3H3" />,
  alert: <path d="M8 2l6.5 11.5h-13zM8 6.5v3.2M8 11.6v.1" />,
  info: <><circle cx="8" cy="8" r="6.2" /><path d="M8 7.2v4M8 4.8v.1" /></>,
  bolt: <path d="M9 1.5L3.5 9H8l-1 5.5L12.5 7H8z" />,
  refresh: <path d="M13 8a5 5 0 11-1.5-3.5M13 2.5v3h-3" />,
  shield: <path d="M8 1.5l5 2v4c0 3-2.2 5.6-5 7-2.8-1.4-5-4-5-7v-4z" />,
  calendar: <><rect x="2" y="3" width="12" height="11" rx="1" /><path d="M2 6.5h12M5.5 1.5v3M10.5 1.5v3" /></>,
  grid: <path d="M2.5 2.5h4.5v4.5H2.5zM9 2.5h4.5v4.5H9zM2.5 9h4.5v4.5H2.5zM9 9h4.5v4.5H9z" />,
  list: <path d="M5.5 4h8M5.5 8h8M5.5 12h8M2.5 4h.1M2.5 8h.1M2.5 12h.1" />,
  send: <path d="M14 2L7 9M14 2l-4.5 12L7 9 2 6.5z" />,
  yen: <path d="M4 2l4 5.5L12 2M8 7.5V14M5 8.5h6M5 11h6" />,
};

export function Icon({ name, size = 16, className = "" }: { name: keyof typeof PATHS | string; size?: number; className?: string }) {
  return (
    <svg width={size} height={size} viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth={1.5}
      strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" focusable="false" className={`shrink-0 ${className}`}>
      {PATHS[name] ?? PATHS.info}
    </svg>
  );
}

// ---------------------------------------------------------------------------
// Brand + navigation
// ---------------------------------------------------------------------------
export function Logo({ compact = false }: { compact?: boolean }) {
  return (
    <span className="flex items-center gap-2.5">
      <span className="relative grid h-8 w-8 place-items-center rounded-full bg-[var(--shu)] text-white shadow-[inset_0_-2px_0_rgba(0,0,0,0.15)]">
        <span className="font-display text-[15px] font-semibold leading-none">J</span>
      </span>
      {!compact && (
        <span className="leading-tight">
          <span className="block whitespace-nowrap text-[15px] font-semibold tracking-tight">Japan-Ready <span className="text-[var(--shu)]">OS</span></span>
          <span className="hidden text-[11.5px] text-[var(--ink-3)] sm:block">Romanian food → Japanese buyers</span>
        </span>
      )}
    </span>
  );
}

export function Nav() {
  return (
    <header className="no-print sticky top-0 z-30 border-b border-[var(--line)] bg-[color-mix(in_srgb,var(--paper)_88%,transparent)] backdrop-blur-md">
      <div className="mx-auto flex max-w-7xl items-center justify-between gap-3 px-4 py-2.5 sm:px-6">
        <Link href="/" className="rounded-md" aria-label="Japan-Ready OS home"><Logo /></Link>
        <nav aria-label="Main" className="flex items-center gap-1.5 text-sm">
          <Link className="btn btn-ghost hidden sm:inline-flex" href="/w?job=demo">Demo workspace</Link>
          <Link className="btn btn-primary" href="/new"><Icon name="plus" /> <span>New analysis</span></Link>
        </nav>
      </div>
    </header>
  );
}

// ---------------------------------------------------------------------------
// Layout primitives
// ---------------------------------------------------------------------------
export function Panel({
  title, eyebrow, right, children, className = "", id, pad = true,
}: { title?: ReactNode; eyebrow?: ReactNode; right?: ReactNode; children: ReactNode; className?: string; id?: string; pad?: boolean }) {
  return (
    <section className={`panel min-w-0 ${pad ? "p-4 sm:p-5" : ""} ${className}`} id={id} aria-labelledby={title && id ? `${id}-h` : undefined}>
      {(title || eyebrow || right) && (
        <header className={`mb-4 flex flex-wrap items-start justify-between gap-x-4 gap-y-2 ${pad ? "" : "px-4 pt-4 sm:px-5 sm:pt-5"}`}>
          <div className="min-w-0">
            {eyebrow && <div className="eyebrow">{eyebrow}</div>}
            {title && <h2 id={id ? `${id}-h` : undefined} className="mt-1 text-[17px] font-semibold tracking-tight">{title}</h2>}
          </div>
          {right && <div className="flex shrink-0 flex-wrap items-center gap-2">{right}</div>}
        </header>
      )}
      {children}
    </section>
  );
}

export function Kpi({ label, value, sub, tone = "ink" }: { label: string; value: ReactNode; sub?: ReactNode; tone?: "ink" | "shu" | "matcha" | "ai" | "ochre" }) {
  const color = { ink: "var(--ink)", shu: "var(--shu)", matcha: "var(--matcha)", ai: "var(--ai)", ochre: "var(--ochre)" }[tone];
  return (
    <div className="panel min-w-0 p-4">
      <div className="eyebrow truncate">{label}</div>
      <div className="font-display num mt-2 text-[30px] leading-none" style={{ color }}>{value}</div>
      {sub && <div className="mt-2 text-[12.5px] leading-snug text-[var(--ink-2)]">{sub}</div>}
    </div>
  );
}

export function Meter({ value, max = 100, tone = "ink", label, height = 6 }: { value: number; max?: number; tone?: string; label?: string; height?: number }) {
  const pctv = Math.max(0, Math.min(100, (value / max) * 100));
  const color = tone.startsWith("var(") || tone.startsWith("#") ? tone : `var(--${tone})`;
  return (
    <div className="w-full overflow-hidden rounded-full bg-[var(--paper-3)]" style={{ height }} role="meter"
      aria-valuemin={0} aria-valuemax={max} aria-valuenow={Math.round(value)} aria-label={label ?? "value"}>
      <div className="h-full rounded-full transition-[width] duration-500" style={{ width: `${pctv}%`, background: color }} />
    </div>
  );
}

export function Ring({ value, size = 64, stroke = 6, label }: { value: number; size?: number; stroke?: number; label: string }) {
  const r = (size - stroke) / 2;
  const c = 2 * Math.PI * r;
  const v = Math.max(0, Math.min(100, value));
  const color = v >= 70 ? "var(--matcha)" : v >= 50 ? "var(--ochre)" : "var(--shu)";
  return (
    <div className="relative shrink-0" style={{ width: size, height: size }} role="img" aria-label={`${label}: ${Math.round(v)} of 100`}>
      <svg width={size} height={size} className="-rotate-90">
        <circle cx={size / 2} cy={size / 2} r={r} stroke="var(--paper-3)" strokeWidth={stroke} fill="none" />
        <circle cx={size / 2} cy={size / 2} r={r} stroke={color} strokeWidth={stroke} fill="none" strokeLinecap="round"
          strokeDasharray={c} strokeDashoffset={c * (1 - v / 100)} style={{ transition: "stroke-dashoffset 600ms" }} />
      </svg>
      <span className="font-display num absolute inset-0 grid place-items-center text-[17px]">{Math.round(v)}</span>
    </div>
  );
}

export function Empty({ title, children, icon = "info" }: { title: string; children?: ReactNode; icon?: string }) {
  return (
    <div className="flex flex-col items-center rounded-lg border border-dashed border-[var(--line-2)] px-5 py-10 text-center">
      <span className="grid h-10 w-10 place-items-center rounded-full bg-[var(--paper-2)] text-[var(--ink-3)]"><Icon name={icon} size={18} /></span>
      <div className="mt-3 font-medium">{title}</div>
      {children && <div className="mt-1 max-w-md text-sm text-[var(--ink-2)]">{children}</div>}
    </div>
  );
}

export function Spinner({ label = "Loading" }: { label?: string }) {
  return (
    <span role="status" className="inline-flex items-center gap-2 text-sm text-[var(--ink-2)]">
      <svg className="animate-spin" width="16" height="16" viewBox="0 0 16 16" aria-hidden="true">
        <circle cx="8" cy="8" r="6" stroke="var(--line-2)" strokeWidth="2" fill="none" />
        <path d="M14 8a6 6 0 00-6-6" stroke="var(--shu)" strokeWidth="2" fill="none" strokeLinecap="round" />
      </svg>
      {label}
    </span>
  );
}

export function Callout({ tone = "info", title, children, className = "" }: { tone?: "info" | "warn" | "danger" | "ok"; title?: ReactNode; children?: ReactNode; className?: string }) {
  const s = {
    info: ["var(--ai)", "var(--ai-soft)", "info"],
    warn: ["var(--ochre)", "var(--ochre-soft)", "alert"],
    danger: ["var(--shu)", "var(--shu-soft)", "alert"],
    ok: ["var(--matcha)", "var(--matcha-soft)", "check"],
  }[tone];
  return (
    <div className={`flex gap-3 rounded-lg border px-4 py-3 text-sm ${className}`} style={{ borderColor: `color-mix(in srgb, ${s[0]} 35%, transparent)`, background: s[1] }}
      role={tone === "danger" ? "alert" : undefined}>
      <span style={{ color: s[0] }} className="mt-0.5"><Icon name={s[2]} /></span>
      <div className="min-w-0">
        {title && <div className="font-semibold" style={{ color: s[0] }}>{title}</div>}
        {children && <div className="text-[var(--ink-2)] [&_a]:underline">{children}</div>}
      </div>
    </div>
  );
}

// ---------------------------------------------------------------------------
// Badges
// ---------------------------------------------------------------------------
export function StatusBadge({ status }: { status: VerificationStatus }) {
  return <span className={`badge badge-dot b-${status}`}>{EVIDENCE_LABEL[status]}</span>;
}

export function TierBadge({ tier }: { tier: MatchTier }) {
  const cls = tier === "high" ? "b-verified" : tier === "medium" ? "b-inferred" : "b-unknown";
  return <span className={`badge ${cls}`}>{tier === "review" ? "Needs review" : tier === "high" ? "High fit" : "Medium fit"}</span>;
}

export function StageBadge({ stage }: { stage: PipelineStage }) {
  const cls = stage === "replied" || stage === "approved" || stage === "sent" ? "b-verified" : stage === "declined" ? "b-rejected" : stage === "proposal_drafted" ? "b-inferred" : "b-neutral";
  return <span className={`badge ${cls}`}>{stageLabel(stage)}</span>;
}

export function PriorityChip({ priority }: { priority: "blocker" | "important" | "check" }) {
  const map = { blocker: ["b-rejected", "Blocker"], important: ["b-inferred", "Important"], check: ["b-unknown", "Check"] } as const;
  return <span className={`badge ${map[priority][0]}`}>{map[priority][1]}</span>;
}

export const TASK_COLOR: Record<TaskStatus, string> = {
  pending: "var(--line-2)",
  running: "var(--ai)",
  done: "var(--matcha)",
  failed: "var(--shu)",
  skipped: "var(--ink-3)",
};

export function TaskStatusChip({ status }: { status: TaskStatus }) {
  const cls = { pending: "b-neutral", running: "b-unknown", done: "b-verified", failed: "b-rejected", skipped: "b-neutral" }[status];
  return (
    <span className={`badge ${cls}`}>
      <span className={`h-1.5 w-1.5 rounded-full ${status === "running" ? "anim-pulse" : ""}`} style={{ background: TASK_COLOR[status] }} />
      {TASK_LABEL[status]}
    </span>
  );
}

export function ExternalLink({ href, children, className = "link" }: { href?: string | null; children: ReactNode; className?: string }) {
  const safe = safeHttpUrl(href);
  if (!safe) return <span>{children}</span>;
  return (
    <a href={safe} target="_blank" rel="noopener noreferrer" className={`inline-flex items-center gap-1 ${className}`}>
      {children}
      <Icon name="ext" size={12} />
      <span className="sr-only">(opens in a new tab)</span>
    </a>
  );
}

// ---------------------------------------------------------------------------
// Drawer (modal side panel)
// ---------------------------------------------------------------------------
export function Drawer({ open, onClose, title, subtitle, children, width = 640 }: {
  open: boolean; onClose: () => void; title: ReactNode; subtitle?: ReactNode; children: ReactNode; width?: number;
}) {
  const ref = useRef<HTMLDivElement>(null);
  const titleId = useId();
  useEffect(() => {
    if (!open) return;
    const prev = document.activeElement as HTMLElement | null;
    const node = ref.current;
    node?.focus();
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
      if (e.key === "Tab" && node) {
        const f = node.querySelectorAll<HTMLElement>('a[href],button:not([disabled]),textarea,input,select,[tabindex]:not([tabindex="-1"])');
        if (!f.length) return;
        const first = f[0];
        const last = f[f.length - 1];
        if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last.focus(); }
        else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus(); }
      }
    };
    document.addEventListener("keydown", onKey);
    const overflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    return () => {
      document.removeEventListener("keydown", onKey);
      document.body.style.overflow = overflow;
      prev?.focus?.();
    };
  }, [open, onClose]);
  if (!open) return null;
  return (
    <div className="fixed inset-0 z-50 flex justify-end">
      <div className="absolute inset-0 bg-[rgba(26,25,23,0.38)] backdrop-blur-[2px]" onClick={onClose} aria-hidden="true" />
      <div ref={ref} role="dialog" aria-modal="true" aria-labelledby={titleId} tabIndex={-1}
        className="anim-in relative flex h-full w-full flex-col border-l border-[var(--line)] bg-[var(--paper)] shadow-2xl outline-none"
        style={{ maxWidth: width }}>
        <div className="flex items-start justify-between gap-3 border-b border-[var(--line)] bg-[var(--card)] px-5 py-4">
          <div className="min-w-0">
            <h2 id={titleId} className="text-lg font-semibold leading-snug">{title}</h2>
            {subtitle && <div className="mt-1 text-sm text-[var(--ink-2)]">{subtitle}</div>}
          </div>
          <button className="btn btn-ghost btn-sm" onClick={onClose} aria-label="Close panel"><Icon name="x" /></button>
        </div>
        <div className="min-h-0 flex-1 overflow-y-auto px-5 py-5">{children}</div>
      </div>
    </div>
  );
}

export function SegmentedControl<T extends string>({ value, onChange, options, label }: {
  value: T; onChange: (v: T) => void; options: { value: T; label: ReactNode }[]; label: string;
}) {
  return (
    <div role="radiogroup" aria-label={label} className="inline-flex rounded-lg border border-[var(--line-2)] bg-[var(--card)] p-0.5">
      {options.map((o) => (
        <button key={o.value} role="radio" aria-checked={value === o.value} onClick={() => onChange(o.value)}
          className={`inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 text-[13px] font-medium transition-colors ${value === o.value ? "bg-[var(--ink)] text-[var(--paper)]" : "text-[var(--ink-2)] hover:text-[var(--ink)]"}`}>
          {o.label}
        </button>
      ))}
    </div>
  );
}
