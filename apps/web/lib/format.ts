import type { ChannelType, PipelineStage, TaskStatus, VerificationStatus } from "./types";

export const yen = (v: number | null | undefined) =>
  v == null || Number.isNaN(v) ? "—" : `¥${Math.round(v).toLocaleString("en-US")}`;

export const pct = (v: number) => `${Math.round(v)}%`;

export function duration(ms?: number | null): string {
  if (ms == null) return "—";
  if (ms < 1000) return `${ms} ms`;
  if (ms < 60000) return `${(ms / 1000).toFixed(ms < 10000 ? 1 : 0)} s`;
  if (ms < 3600000) {
    const m = Math.floor(ms / 60000);
    return `${m} min ${Math.round((ms % 60000) / 1000)} s`;
  }
  if (ms < 86400000) return `${Math.floor(ms / 3600000)} h ${Math.round((ms % 3600000) / 60000)} min`;
  return `${Math.floor(ms / 86400000)} d ${Math.round((ms % 86400000) / 3600000)} h`;
}

export function clock(iso: string): string {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "";
  return d.toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit", second: "2-digit" });
}

export function shortDate(iso: string): string {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "";
  return d.toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" });
}

export function relative(iso: string): string {
  const d = new Date(iso).getTime();
  if (Number.isNaN(d)) return "";
  const s = Math.round((Date.now() - d) / 1000);
  if (s < 60) return "just now";
  if (s < 3600) return `${Math.round(s / 60)} min ago`;
  if (s < 86400) return `${Math.round(s / 3600)} h ago`;
  return shortDate(iso);
}

/** Adds n business days (Mon–Fri) to a date. Japanese public holidays are not modelled. */
export function addBusinessDays(from: Date, n: number): Date {
  const d = new Date(from);
  let left = n;
  while (left > 0) {
    d.setDate(d.getDate() + 1);
    const day = d.getDay();
    if (day !== 0 && day !== 6) left--;
  }
  return d;
}

export const CHANNEL_LABEL: Record<ChannelType, string> = {
  importer: "Importer",
  distributor: "Distributor",
  trading_company: "Trading company",
  retailer: "Retailer",
  department_store: "Department store",
  e_commerce: "E-commerce",
  food_service: "Food service",
  other: "Other",
};

export const STAGES: { key: PipelineStage; label: string; ja: string }[] = [
  { key: "discovered", label: "Discovered", ja: "発見" },
  { key: "researched", label: "Researched", ja: "調査済" },
  { key: "qualified", label: "Qualified", ja: "有望" },
  { key: "proposal_drafted", label: "Proposal drafted", ja: "提案書案" },
  { key: "approved", label: "Approved", ja: "承認済" },
  { key: "sent", label: "Sent", ja: "送付済" },
  { key: "replied", label: "Replied", ja: "返信" },
  { key: "declined", label: "Declined", ja: "見送り" },
];
export const stageLabel = (s: PipelineStage) => STAGES.find((x) => x.key === s)?.label ?? s;

export const EVIDENCE_LABEL: Record<VerificationStatus, string> = {
  verified: "Verified",
  inferred: "AI inference",
  unknown: "Needs verification",
  rejected: "Rejected",
};

export const TASK_LABEL: Record<TaskStatus, string> = {
  pending: "Waiting",
  running: "Running",
  done: "Done",
  failed: "Failed",
  skipped: "Skipped",
};

export const PLACEHOLDER_RE = /【要確認[：:]?[^】]*】/g;
export function placeholdersIn(text: string): string[] {
  return Array.from(new Set(text.match(PLACEHOLDER_RE) ?? []));
}

export const shortName = (name: string) => name.split(" — ")[0];

export function initials(name: string): string {
  const parts = name.replace(/\(.*?\)/g, "").trim().split(/\s+/).filter(Boolean);
  return ((parts[0]?.[0] ?? "") + (parts[1]?.[0] ?? "")).toUpperCase() || "·";
}

export function safeHttpUrl(u?: string | null): string | null {
  if (!u) return null;
  try {
    const url = new URL(u);
    return url.protocol === "http:" || url.protocol === "https:" ? url.toString() : null;
  } catch {
    return null;
  }
}

export function hostOf(u?: string | null): string {
  const s = safeHttpUrl(u);
  if (!s) return "";
  try {
    return new URL(s).hostname.replace(/^www\./, "");
  } catch {
    return "";
  }
}
