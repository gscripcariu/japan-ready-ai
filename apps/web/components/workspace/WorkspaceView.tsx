"use client";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useCallback, useEffect, useMemo, type ReactNode } from "react";
import { Callout, Icon, Meter, Spinner } from "@/components/ui";
import { OFFLINE_DEMO_JOB, workspaceHref } from "@/lib/api";
import { hostOf, placeholdersIn } from "@/lib/format";
import { isActive, useJobWorkspace } from "@/lib/useJobWorkspace";
import type { Workspace } from "@/lib/types";
import { AgentsTab } from "./AgentsTab";
import { BuyersTab } from "./BuyersTab";
import { CopilotTab } from "./CopilotTab";
import { FollowupTab } from "./FollowupTab";
import { OverviewTab } from "./OverviewTab";
import { ProductsTab } from "./ProductsTab";
import { ProposalsTab } from "./ProposalsTab";
import { ReportTab } from "./ReportTab";
import type { Ctx, TabKey } from "./shared";

const TABS: { key: TabKey; label: string; ja: string }[] = [
  { key: "overview", label: "Overview", ja: "概要" },
  { key: "agents", label: "Agents", ja: "エージェント" },
  { key: "products", label: "Products", ja: "商品" },
  { key: "buyers", label: "Buyers", ja: "バイヤー" },
  { key: "proposals", label: "Proposals", ja: "提案書" },
  { key: "followup", label: "Follow-up", ja: "フォロー" },
  { key: "copilot", label: "Copilot", ja: "相談" },
  { key: "report", label: "Report", ja: "報告書" },
];

export function WorkspaceView() {
  const params = useSearchParams();
  const router = useRouter();
  const jobId = params.get("job");
  const tabParam = params.get("tab") as TabKey | null;
  const tab: TabKey = TABS.some((t) => t.key === tabParam) ? (tabParam as TabKey) : "overview";
  const jw = useJobWorkspace(jobId);

  const go = useCallback(
    (next: TabKey, extra?: Record<string, string | null>) => {
      const sp = new URLSearchParams(params.toString());
      sp.set("tab", next);
      for (const k of ["p", "product"]) if (!extra || !(k in extra)) sp.delete(k);
      for (const [k, v] of Object.entries(extra ?? {})) (v == null ? sp.delete(k) : sp.set(k, v));
      router.replace(`/w?${sp.toString()}`, { scroll: false });
    },
    [params, router],
  );
  const setParam = useCallback(
    (k: string, v: string | null) => {
      const sp = new URLSearchParams(params.toString());
      if (v == null) sp.delete(k); else sp.set(k, v);
      router.replace(`/w?${sp.toString()}`, { scroll: false });
    },
    [params, router],
  );

  if (!jobId) {
    return (
      <div className="mx-auto max-w-lg py-16 text-center">
        <h1 className="font-display text-2xl">No workspace selected</h1>
        <p className="mt-2 text-sm text-[var(--ink-2)]">Open a project from the home page, or explore the illustrative demo.</p>
        <div className="mt-6 flex justify-center gap-2">
          <Link className="btn btn-primary" href={workspaceHref(OFFLINE_DEMO_JOB)}>Open demo</Link>
          <Link className="btn" href="/">Projects</Link>
        </div>
      </div>
    );
  }
  if (!jw.ws) {
    if (jw.loading) return <div className="py-16 text-center"><Spinner label="Loading workspace…" /></div>;
    return (
      <div className="mx-auto max-w-xl py-12">
        <Callout tone={jw.unreachable ? "info" : "danger"} title={jw.unreachable ? "The analysis server is not reachable" : "This workspace could not be loaded"}>
          <p>{jw.error}</p>
        </Callout>
        <div className="mt-5 flex flex-wrap gap-2">
          <button className="btn btn-primary" onClick={jw.reload}><Icon name="refresh" /> Try again</button>
          <Link className="btn" href={workspaceHref(OFFLINE_DEMO_JOB)}>Open the illustrative offline demo</Link>
          <Link className="btn btn-ghost" href="/">Projects</Link>
        </div>
      </div>
    );
  }

  const ctx: Ctx = { ws: jw.ws, jobId, source: jw.source, go, params, setParam, update: jw.update, refresh: jw.refresh };
  return (
    <div className="min-w-0">
      <Header ws={jw.ws} source={jw.source} driving={jw.driving} warning={jw.warning} onRetry={jw.reload} />
      <Tabs ws={jw.ws} tab={tab} go={go} />
      <div className="mt-6 min-w-0" role="tabpanel" id={`panel-${tab}`} aria-labelledby={`tab-${tab}`}>
        {tab === "overview" && <OverviewTab ctx={ctx} />}
        {tab === "agents" && <AgentsTab ctx={ctx} driving={jw.driving} health={jw.health} />}
        {tab === "products" && <ProductsTab ctx={ctx} />}
        {tab === "buyers" && <BuyersTab ctx={ctx} />}
        {tab === "proposals" && <ProposalsTab ctx={ctx} />}
        {tab === "followup" && <FollowupTab ctx={ctx} />}
        {tab === "copilot" && <CopilotTab ctx={ctx} />}
        {tab === "report" && <ReportTab ctx={ctx} />}
      </div>
    </div>
  );
}

function Header({ ws, source, driving, warning, onRetry }: { ws: Workspace; source: "api" | "offline"; driving: boolean; warning: string | null; onRetry: () => void }) {
  const company = ws.company ?? ws.project.company;
  const name = company?.name ?? (hostOf(ws.project.website_url) || "Reading your website…");
  const active = isActive(ws.job.status);
  const p = ws.job.progress;
  const pctDone = p.total ? Math.round((100 * (p.done + p.failed)) / p.total) : 0;
  const illustrative = company?.is_illustrative || ws.prospects.some((x) => x.candidate.is_illustrative);
  const statusCls = ws.job.status === "completed" ? "b-verified" : ws.job.status === "failed" ? "b-rejected" : "b-unknown";

  return (
    <div>
      <nav aria-label="Breadcrumb" className="flex items-center gap-1.5 text-[13px] text-[var(--ink-3)]">
        <Link href="/" className="hover:text-[var(--ink)]">Projects</Link><span aria-hidden="true">/</span>
        <span className="truncate text-[var(--ink-2)]">{name}</span>
      </nav>
      <div className="mt-2 flex flex-col gap-3 lg:flex-row lg:items-end lg:justify-between">
        <div className="min-w-0">
          <h1 className="font-display break-words text-[28px] leading-tight sm:text-[34px]">{name}</h1>
          <div className="mt-2 flex flex-wrap items-center gap-1.5 text-[13px] text-[var(--ink-2)]">
            <span className={`badge ${statusCls}`}>
              {active && <span className="anim-pulse h-1.5 w-1.5 rounded-full bg-current" />}
              {ws.job.status === "queued" ? "Queued" : ws.job.status === "running" ? "Agents working" : ws.job.status === "completed" ? "Analysis complete" : "Failed"}
            </span>
            <span className={`badge ${ws.job.mode === "live" ? "b-ink" : "b-neutral"}`}>{ws.job.mode === "live" ? "Live research" : "Mock mode"}</span>
            {illustrative && <span className="badge b-inferred">Illustrative data</span>}
            {source === "offline" && <span className="badge b-neutral">Offline demo</span>}
            <span className="ml-1 hidden sm:inline">{company?.products.length ?? 0} products · {ws.prospects.length} prospects · {ws.tasks.length} agent tasks</span>
          </div>
        </div>
        {active && (
          <div className="w-full max-w-sm lg:w-80" aria-live="polite">
            <div className="mb-1.5 flex items-center justify-between text-[12.5px]">
              <span className="text-[var(--ink-2)]">{p.done + p.failed} of {p.total} tasks{driving ? " · driven by this browser" : ""}</span>
              <span className="num font-semibold">{pctDone}%</span>
            </div>
            <div className="sweep rounded-full"><Meter value={pctDone} tone="shu" label="Job progress" height={6} /></div>
          </div>
        )}
      </div>

      {(ws.job.mode === "mock" || illustrative || source === "offline") && (
        <div className="mt-4 flex items-start gap-3 rounded-lg border border-[color-mix(in_srgb,var(--shu)_35%,transparent)] bg-[var(--shu-soft)] px-4 py-3 text-[13.5px]" role="note">
          <span className="mt-0.5 text-[var(--shu)]"><Icon name="flag" /></span>
          <p className="text-[var(--ink-2)]">
            <strong className="text-[var(--shu-deep)]">Illustrative data — do not contact or cite.</strong>{" "}
            {source === "offline" ? "This is the bundled offline demo; edits stay in this browser tab. " : ""}
            {ws.job.mode === "mock" ? "Mock mode uses placeholder companies and sources so the workflow can be explored safely. " : ""}
            Real research runs in live mode against public sources, with every claim labelled.
          </p>
        </div>
      )}
      {ws.job.status === "failed" && (
        <Callout tone="danger" className="mt-4" title="The job stopped with an error">{ws.job.error ?? "One or more agents failed."} Finished results are still shown below.</Callout>
      )}
      {warning && (
        <div className="mt-4 flex flex-wrap items-center justify-between gap-2 rounded-lg border border-[var(--line-2)] bg-[var(--ochre-soft)] px-4 py-2.5 text-[13px]" role="status">
          <span className="text-[var(--ink-2)]">{warning}</span>
          <button className="btn btn-sm" onClick={onRetry}><Icon name="refresh" /> Reconnect</button>
        </div>
      )}
    </div>
  );
}

function Tabs({ ws, tab, go }: { ws: Workspace; tab: TabKey; go: (t: TabKey) => void }) {
  const counts = useMemo(() => {
    const proposals = ws.prospects.filter((p) => p.proposal);
    const ready = proposals.filter((p) => p.proposal && placeholdersIn(p.proposal.body_ja + p.proposal.subject_ja).length === 0 && p.proposal.status === "draft").length;
    const running = ws.tasks.filter((t) => t.status === "running").length;
    return {
      agents: running ? `${running} live` : `${ws.tasks.filter((t) => t.status === "done").length}/${ws.tasks.length}`,
      products: String(ws.products.length),
      buyers: String(ws.prospects.length),
      proposals: ready ? `${ready} ready` : String(proposals.length),
      followup: ws.followup ? String(ws.followup.steps.length) : "",
    } as Partial<Record<TabKey, string>>;
  }, [ws]);
  const activeIdx = TABS.findIndex((t) => t.key === tab);
  useEffect(() => {
    document.getElementById(`tab-${tab}`)?.scrollIntoView({ block: "nearest", inline: "center" });
  }, [tab]);
  const onKey = (e: React.KeyboardEvent) => {
    if (e.key !== "ArrowRight" && e.key !== "ArrowLeft") return;
    e.preventDefault();
    const n = (activeIdx + (e.key === "ArrowRight" ? 1 : TABS.length - 1)) % TABS.length;
    go(TABS[n].key);
    requestAnimationFrame(() => document.getElementById(`tab-${TABS[n].key}`)?.focus());
  };
  return (
    <div className="no-print sticky top-[53px] z-20 -mx-4 mt-5 border-b border-[var(--line)] bg-[color-mix(in_srgb,var(--paper)_92%,transparent)] px-4 backdrop-blur-md sm:-mx-6 sm:px-6">
      <div role="tablist" aria-label="Workspace sections" className="tabbar flex overflow-x-auto" onKeyDown={onKey}>
        {TABS.map((t) => (
          <button key={t.key} id={`tab-${t.key}`} role="tab" aria-selected={tab === t.key} aria-controls={`panel-${t.key}`}
            tabIndex={tab === t.key ? 0 : -1} className="tab" onClick={() => go(t.key)}>
            {t.label}
            {counts[t.key] && <TabCount live={t.key === "agents" && counts.agents?.includes("live")}>{counts[t.key]}</TabCount>}
          </button>
        ))}
      </div>
    </div>
  );
}

function TabCount({ children, live }: { children: ReactNode; live?: boolean }) {
  return (
    <span className={`num rounded-full px-1.5 py-0.5 text-[11px] font-semibold ${live ? "bg-[var(--ai-soft)] text-[var(--ai)]" : "bg-[var(--paper-2)] text-[var(--ink-3)]"}`}>{children}</span>
  );
}
