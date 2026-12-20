"use client";
import { useEffect, useMemo, useRef, useState } from "react";
import { Icon, Panel, TASK_COLOR, TaskStatusChip } from "@/components/ui";
import { clock, duration } from "@/lib/format";
import { isActive } from "@/lib/useJobWorkspace";
import type { Health, TaskStatus, TaskView } from "@/lib/types";
import type { Ctx } from "./shared";

const LANES: { title: string; ja: string; kinds: string[] }[] = [
  { title: "Intake", ja: "受付", kinds: ["intake"] },
  { title: "Product intelligence", ja: "商品分析", kinds: ["product", "regulatory", "market", "pricing", "specsheet"] },
  { title: "Buyer discovery", ja: "バイヤー探索", kinds: ["discovery", "dossier", "match"] },
  { title: "Outreach", ja: "提案", kinds: ["shortlist", "proposal", "simulation", "followup"] },
  { title: "Assurance", ja: "品質保証", kinds: ["qa", "report"] },
];
const KIND_ORDER = LANES.flatMap((l) => l.kinds);
const STATUS_ORDER: TaskStatus[] = ["running", "pending", "done", "failed", "skipped"];

export function AgentsTab({ ctx, driving, health }: { ctx: Ctx; driving: boolean; health: Health | null }) {
  const { ws, source } = ctx;
  const active = isActive(ws.job.status);
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    if (!active) return;
    const t = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(t);
  }, [active]);

  const counts = useMemo(() => {
    const c: Record<TaskStatus, number> = { pending: 0, running: 0, done: 0, failed: 0, skipped: 0 };
    for (const t of ws.tasks) c[t.status]++;
    return c;
  }, [ws.tasks]);
  const total = ws.tasks.length;
  const finished = counts.done + counts.failed + counts.skipped;
  const pctDone = total ? Math.round((100 * finished) / total) : 0;
  const start = new Date(ws.job.created_at).getTime();
  const end = ws.job.finished_at ? new Date(ws.job.finished_at).getTime() : active ? now : new Date(ws.job.updated_at).getTime();
  const elapsed = Math.max(0, end - start);
  const computeMs = ws.tasks.reduce((n, t) => n + (t.duration_ms ?? 0), 0);

  const lanes = useMemo(() => {
    const known = new Set(KIND_ORDER);
    const extra = ws.tasks.filter((t) => !known.has(t.kind));
    const all = LANES.map((l) => ({ ...l, tasks: ws.tasks.filter((t) => l.kinds.includes(t.kind)) }));
    if (extra.length) all.push({ title: "Other", ja: "その他", kinds: [], tasks: extra });
    for (const l of all) l.tasks.sort((a, b) => KIND_ORDER.indexOf(a.kind) - KIND_ORDER.indexOf(b.kind) || a.key.localeCompare(b.key));
    return all;
  }, [ws.tasks]);

  return (
    <div className="space-y-6">
      {/* Mission strip */}
      <section className="panel overflow-hidden" aria-label="Job progress">
        <div className="grid gap-0 md:grid-cols-[minmax(0,1.2fr)_minmax(0,2fr)]">
          <div className="border-b border-[var(--line)] p-5 md:border-b-0 md:border-r">
            <div className="eyebrow flex items-center gap-2">
              {active ? <><span className="anim-pulse h-2 w-2 rounded-full bg-[var(--shu)]" /> Live · agents working</> : ws.job.status === "completed" ? "Run complete" : ws.job.status}
            </div>
            <div className="mt-3 flex items-end gap-3">
              <span className="font-display num text-[56px] leading-none">{pctDone}<span className="text-[28px] text-[var(--ink-3)]">%</span></span>
              <span className="mb-1.5 text-[13px] leading-snug text-[var(--ink-2)]">{finished} of {total} tasks<br />{duration(elapsed)} elapsed</span>
            </div>
            <div className={`mt-4 h-2 overflow-hidden rounded-full bg-[var(--paper-3)] ${active ? "sweep" : ""}`} role="progressbar" aria-valuemin={0} aria-valuemax={100} aria-valuenow={pctDone} aria-label="Tasks finished">
              <div className="flex h-full">
                <div style={{ width: `${(100 * counts.done) / Math.max(1, total)}%`, background: "var(--matcha)" }} className="transition-[width] duration-500" />
                <div style={{ width: `${(100 * counts.failed) / Math.max(1, total)}%`, background: "var(--shu)" }} />
                <div style={{ width: `${(100 * counts.skipped) / Math.max(1, total)}%`, background: "var(--ink-3)" }} />
                <div style={{ width: `${(100 * counts.running) / Math.max(1, total)}%`, background: "var(--ai)" }} className="anim-pulse" />
              </div>
            </div>
            <div className="mt-3 flex flex-wrap gap-1.5">
              {STATUS_ORDER.filter((s) => counts[s]).map((s) => (
                <span key={s} className="inline-flex items-center gap-1.5 rounded-full border border-[var(--line)] bg-[var(--card)] px-2 py-0.5 text-[12px]">
                  <span className="h-1.5 w-1.5 rounded-full" style={{ background: TASK_COLOR[s] }} />
                  <span className="num font-semibold">{counts[s]}</span> <span className="text-[var(--ink-2)]">{s}</span>
                </span>
              ))}
            </div>
          </div>
          <dl className="grid grid-cols-2 gap-px bg-[var(--line)] sm:grid-cols-4">
            <Stat label="Execution" value={source === "offline" ? "Recorded run" : driving ? "This browser" : health?.client_executes ? "Browser-driven" : "Server"} sub={source === "offline" ? "bundled offline demo" : driving ? "calling /tick, one step at a time" : health?.client_executes ? "serverless — resumes on reload" : "durable background worker"} />
            <Stat label="Mode" value={ws.job.mode === "live" ? "Live" : "Mock"} sub={ws.job.mode === "live" ? "public sources + model" : "deterministic, offline"} />
            <Stat label="Model calls" value={String(ws.telemetry_summary.calls ?? 0)} sub={`${ws.telemetry_summary.live_calls ?? 0} live`} />
            <Stat label="Agent compute" value={duration(computeMs)} sub={`${ws.events.length} events logged`} />
          </dl>
        </div>
      </section>

      {/* DAG lanes */}
      <Panel eyebrow="Task graph" title="Who is doing what" right={<Legend />} pad={false}>
        <div className="overflow-x-auto px-4 pb-4 sm:px-5 sm:pb-5">
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:min-w-[880px] lg:grid-cols-5" role="list" aria-label="Agent lanes">
            {lanes.slice(0, 5).map((l, i) => <Lane key={l.title} lane={l} index={i} last={i === 4} />)}
          </div>
          {lanes[5] && <div className="mt-3"><Lane lane={lanes[5]} index={5} last /></div>}
          {total === 0 && <p className="py-8 text-center text-sm text-[var(--ink-2)]">The planner is creating the first tasks…</p>}
        </div>
      </Panel>

      <div className="grid min-w-0 gap-6 lg:grid-cols-[minmax(0,1.5fr)_minmax(0,1fr)]">
        <EventStream ctx={ctx} live={active} />
        <Telemetry ctx={ctx} />
      </div>
    </div>
  );
}

function Stat({ label, value, sub }: { label: string; value: string; sub: string }) {
  return (
    <div className="bg-[var(--card)] p-4">
      <dt className="eyebrow">{label}</dt>
      <dd className="mt-2 text-[18px] font-semibold tracking-tight">{value}</dd>
      <dd className="mt-0.5 text-[12px] text-[var(--ink-3)]">{sub}</dd>
    </div>
  );
}

function Legend() {
  return (
    <div className="flex flex-wrap gap-2 text-[11.5px] text-[var(--ink-2)]">
      {(["running", "done", "pending", "failed", "skipped"] as TaskStatus[]).map((s) => (
        <span key={s} className="inline-flex items-center gap-1"><span className="h-2 w-2 rounded-full" style={{ background: TASK_COLOR[s] }} />{s}</span>
      ))}
    </div>
  );
}

function Lane({ lane, index, last }: { lane: { title: string; ja: string; tasks: TaskView[] }; index: number; last: boolean }) {
  const done = lane.tasks.filter((t) => t.status === "done").length;
  const running = lane.tasks.some((t) => t.status === "running");
  const failed = lane.tasks.some((t) => t.status === "failed");
  const complete = lane.tasks.length > 0 && lane.tasks.every((t) => t.status === "done" || t.status === "skipped");
  return (
    <div role="listitem" className={`relative flex min-w-0 flex-col rounded-lg border ${running ? "border-[color-mix(in_srgb,var(--ai)_45%,transparent)] bg-[color-mix(in_srgb,var(--ai-soft)_45%,var(--card))]" : "border-[var(--line)] bg-[var(--paper)]"}`}>
      {!last && (
        <span className="absolute -right-[11px] top-[22px] z-10 hidden lg:grid h-5 w-5 place-items-center rounded-full border border-[var(--line)] bg-[var(--card)] text-[var(--ink-3)]" aria-hidden="true">
          <Icon name="arrow" size={11} />
        </span>
      )}
      <div className="flex items-center justify-between gap-2 border-b border-[var(--line)] px-3 py-2.5">
        <div className="min-w-0">
          <div className="text-[11px] font-semibold tracking-wide text-[var(--ink-3)]">{String(index + 1).padStart(2, "0")} · <span className="jp tracking-normal">{lane.ja}</span></div>
          <div className="truncate text-[13.5px] font-semibold">{lane.title}</div>
        </div>
        <span className={`num shrink-0 rounded-full px-2 py-0.5 text-[11px] font-semibold ${failed ? "bg-[var(--shu-soft)] text-[var(--shu)]" : complete ? "bg-[var(--matcha-soft)] text-[var(--matcha)]" : running ? "bg-[var(--ai-soft)] text-[var(--ai)]" : "bg-[var(--paper-2)] text-[var(--ink-3)]"}`}>
          {complete ? <Icon name="check" size={11} className="inline" /> : null} {done}/{lane.tasks.length}
        </span>
      </div>
      <ul className="flex flex-col gap-1.5 p-2">
        {lane.tasks.length === 0 && <li className="rounded-md border border-dashed border-[var(--line-2)] px-2 py-3 text-center text-[11.5px] text-[var(--ink-3)]">waiting for upstream</li>}
        {groupByKind(lane.tasks).map((g) => (g.length === 1 ? <TaskCard key={g[0].key} t={g[0]} /> : <TaskGroup key={g[0].kind} tasks={g} />))}
      </ul>
    </div>
  );
}

function groupByKind(tasks: TaskView[]): TaskView[][] {
  const m = new Map<string, TaskView[]>();
  for (const t of tasks) m.set(t.kind, [...(m.get(t.kind) ?? []), t]);
  return [...m.values()];
}

function TaskGroup({ tasks }: { tasks: TaskView[] }) {
  const done = tasks.filter((t) => t.status === "done").length;
  const running = tasks.some((t) => t.status === "running");
  const failed = tasks.some((t) => t.status === "failed");
  const status: TaskStatus = failed ? "failed" : running ? "running" : done === tasks.length ? "done" : tasks.every((t) => t.status === "skipped") ? "skipped" : "pending";
  const ms = tasks.reduce((n, t) => n + (t.duration_ms ?? 0), 0);
  return (
    <li className={`relative rounded-md border bg-[var(--card)] px-2.5 py-2 ${running ? "border-[color-mix(in_srgb,var(--ai)_50%,transparent)]" : "border-[var(--line)]"}`}>
      <span className="absolute inset-y-1.5 left-0 w-[3px] rounded-r" style={{ background: TASK_COLOR[status] }} aria-hidden="true" />
      <div className="flex items-center justify-between gap-2 pl-1">
        <span className="truncate text-[12.5px] font-semibold">{tasks[0].agent || tasks[0].kind} <span className="num font-normal text-[var(--ink-3)]">×{tasks.length}</span></span>
        <span className="num shrink-0 text-[10.5px] text-[var(--ink-3)]">{running ? <span className="anim-pulse text-[var(--ai)]">●</span> : done ? duration(ms) : "—"}</span>
      </div>
      <ul className="mt-1.5 space-y-[3px] pl-1">
        {tasks.map((t) => (
          <li key={t.key} className="flex items-center gap-1.5 text-[10.5px]" title={`${t.key}${t.detail ? ` — ${t.detail}` : ""}`}>
            <span className={`h-1.5 w-1.5 shrink-0 rounded-full ${t.status === "running" ? "anim-pulse" : ""}`} style={{ background: TASK_COLOR[t.status] }} />
            <span className="min-w-0 flex-1 truncate font-mono text-[var(--ink-2)]">{t.key.split(":").slice(1).join(":") || t.key}</span>
            <span className="num shrink-0 text-[var(--ink-3)]">{t.status === "done" ? duration(t.duration_ms) : t.status}</span>
            <span className="sr-only">{t.status}</span>
          </li>
        ))}
      </ul>
      {tasks.find((t) => t.status === "running" || t.status === "failed")?.detail && (
        <div className="mt-1 line-clamp-2 pl-1 text-[11px] leading-snug text-[var(--ink-2)]">{tasks.find((t) => t.status === "running" || t.status === "failed")?.detail}</div>
      )}
    </li>
  );
}

function TaskCard({ t }: { t: TaskView }) {
  const target = t.key.includes(":") ? t.key.split(":").slice(1).join(":") : "";
  return (
    <li className={`group relative rounded-md border bg-[var(--card)] px-2.5 py-2 transition-shadow hover:shadow-sm ${t.status === "running" ? "border-[color-mix(in_srgb,var(--ai)_50%,transparent)]" : "border-[var(--line)]"}`}
      title={`${t.agent} · ${t.key}${t.deps.length ? `\nafter: ${t.deps.join(", ")}` : ""}${t.detail ? `\n${t.detail}` : ""}`}>
      <span className="absolute inset-y-1.5 left-0 w-[3px] rounded-r" style={{ background: TASK_COLOR[t.status] }} aria-hidden="true" />
      <div className="flex items-center justify-between gap-2 pl-1">
        <span className="truncate text-[12.5px] font-semibold">{t.agent || t.kind}</span>
        <span className="num shrink-0 text-[10.5px] text-[var(--ink-3)]">{t.status === "running" ? <span className="anim-pulse text-[var(--ai)]">●</span> : duration(t.duration_ms)}</span>
      </div>
      <div className="truncate pl-1 font-mono text-[10.5px] text-[var(--ink-3)]">{target || t.kind}</div>
      {t.detail && <div className="mt-0.5 line-clamp-2 pl-1 text-[11.5px] leading-snug text-[var(--ink-2)]">{t.detail}</div>}
      <span className="sr-only">Status: {t.status}</span>
    </li>
  );
}

function EventStream({ ctx, live }: { ctx: Ctx; live: boolean }) {
  const { ws } = ctx;
  const ref = useRef<HTMLDivElement>(null);
  const [follow, setFollow] = useState(true);
  const [filter, setFilter] = useState<"all" | "warn">("all");
  const events = filter === "all" ? ws.events : ws.events.filter((e) => e.level !== "info");
  const lastSeq = ws.events[ws.events.length - 1]?.seq;
  useEffect(() => {
    const el = ref.current;
    if (el && follow) el.scrollTop = el.scrollHeight;
  }, [lastSeq, follow, filter]);
  const last = ws.events[ws.events.length - 1];

  return (
    <section className="console min-w-0 overflow-hidden" aria-label="Agent event stream">
      <div className="flex items-center justify-between gap-2 border-b border-[#2f2c27] px-4 py-2.5">
        <div className="flex items-center gap-2 text-[12px] text-[#bdb5a6]">
          <span className="flex gap-1" aria-hidden="true"><span className="h-2.5 w-2.5 rounded-full bg-[#c3402a]" /><span className="h-2.5 w-2.5 rounded-full bg-[#9a6c17]" /><span className="h-2.5 w-2.5 rounded-full bg-[#4f6b3a]" /></span>
          <span className="ml-1 font-sans font-semibold tracking-wide text-[#e9e4d8]">Event stream</span>
          {live && <span className="inline-flex items-center gap-1 rounded bg-[#3a1d17] px-1.5 py-0.5 text-[10px] font-bold uppercase tracking-wider text-[#ff8a73]"><span className="anim-pulse h-1.5 w-1.5 rounded-full bg-[#ff8a73]" />live</span>}
        </div>
        <div className="flex items-center gap-1 font-sans">
          {(["all", "warn"] as const).map((f) => (
            <button key={f} onClick={() => setFilter(f)} aria-pressed={filter === f}
              className={`rounded px-2 py-1 text-[11.5px] ${filter === f ? "bg-[#3a372f] text-white" : "text-[#a69e90] hover:text-white"}`}>
              {f === "all" ? "All" : "Warnings"}
            </button>
          ))}
        </div>
      </div>
      <div ref={ref} className="h-[380px] overflow-y-auto px-4 py-3" tabIndex={0} aria-label="Event log"
        onScroll={(e) => {
          const el = e.currentTarget;
          setFollow(el.scrollHeight - el.scrollTop - el.clientHeight < 24);
        }}>
        {events.length === 0 && <div className="text-[#8f877a]">Waiting for the first event…</div>}
        {events.map((e) => (
          <div key={e.seq} className="grid grid-cols-[auto_minmax(0,1fr)] gap-x-3 sm:grid-cols-[auto_9.5rem_minmax(0,1fr)]">
            <span className="num text-[#7d766a]">{clock(e.at)}</span>
            <span className={`hidden truncate sm:block ${e.level === "error" ? "text-[#ff8a73]" : e.level === "warn" ? "text-[#e2b25a]" : "text-[#9fc28a]"}`}>{e.agent || "engine"}</span>
            <span className={`min-w-0 break-words ${e.level === "error" ? "text-[#ff8a73]" : e.level === "warn" ? "text-[#f0cf8f]" : "text-[#e9e4d8]"}`}>
              <span className={`sm:hidden ${e.level === "warn" ? "text-[#e2b25a]" : "text-[#9fc28a]"}`}>{e.agent || "engine"} › </span>
              {e.message}
              {e.task_key && !e.message.includes(e.task_key) && <span className="ml-2 text-[#6f685d]">[{e.task_key}]</span>}
            </span>
          </div>
        ))}
        {live && <div className="mt-1 text-[#6f685d]"><span className="anim-pulse">▍</span></div>}
      </div>
      {!follow && (
        <div className="border-t border-[#2f2c27] px-4 py-2 text-right font-sans">
          <button className="text-[12px] text-[#e9e4d8] underline" onClick={() => setFollow(true)}>Jump to latest</button>
        </div>
      )}
      <p className="sr-only" aria-live="polite">{live && last ? `${last.agent}: ${last.message}` : ""}</p>
    </section>
  );
}

function Telemetry({ ctx }: { ctx: Ctx }) {
  const { ws } = ctx;
  const t = ws.telemetry_summary;
  const models = Array.isArray(t.models) ? t.models : t.models ? Object.keys(t.models) : [];
  const byAgent = useMemo(() => {
    const m = new Map<string, { ms: number; n: number }>();
    for (const task of ws.tasks) {
      const k = task.agent || task.kind;
      const cur = m.get(k) ?? { ms: 0, n: 0 };
      cur.ms += task.duration_ms ?? 0;
      cur.n += 1;
      m.set(k, cur);
    }
    return [...m.entries()].sort((a, b) => b[1].ms - a[1].ms);
  }, [ws.tasks]);
  const max = Math.max(1, ...byAgent.map(([, v]) => v.ms));
  const tokens = (t.prompt_tokens ?? 0) + (t.completion_tokens ?? 0);

  return (
    <Panel eyebrow="Telemetry" title="Cost & compute">
      <dl className="grid grid-cols-3 gap-3">
        <div className="rounded-lg bg-[var(--paper-2)] p-3"><dt className="text-[11.5px] text-[var(--ink-3)]">Model calls</dt><dd className="font-display num mt-1 text-[22px]">{t.calls ?? 0}</dd></div>
        <div className="rounded-lg bg-[var(--paper-2)] p-3"><dt className="text-[11.5px] text-[var(--ink-3)]">Live calls</dt><dd className="font-display num mt-1 text-[22px]">{t.live_calls ?? 0}</dd></div>
        <div className="rounded-lg bg-[var(--paper-2)] p-3"><dt className="text-[11.5px] text-[var(--ink-3)]">Tokens</dt><dd className="font-display num mt-1 text-[22px]">{tokens >= 1000 ? `${(tokens / 1000).toFixed(1)}k` : tokens}</dd></div>
      </dl>
      <p className="mt-2 text-[12px] text-[var(--ink-3)]">
        {(t.prompt_tokens ?? 0).toLocaleString("en-US")} in · {(t.completion_tokens ?? 0).toLocaleString("en-US")} out
        {models.length ? ` · ${models.join(", ")}` : ""}
      </p>
      <h3 className="mt-5 text-[12px] font-semibold uppercase tracking-[0.12em] text-[var(--ink-3)]">Time by agent</h3>
      <ul className="mt-2 space-y-2">
        {byAgent.filter(([, v]) => v.ms > 0).slice(0, 9).map(([agent, v]) => (
          <li key={agent} className="grid grid-cols-[minmax(0,8.5rem)_minmax(0,1fr)_auto] items-center gap-2 text-[12.5px]">
            <span className="truncate">{agent}{v.n > 1 && <span className="text-[var(--ink-3)]"> ×{v.n}</span>}</span>
            <span className="h-2 overflow-hidden rounded-full bg-[var(--paper-3)]"><span className="block h-full rounded-full bg-[var(--ink)]" style={{ width: `${(100 * v.ms) / max}%` }} /></span>
            <span className="num w-14 text-right text-[var(--ink-2)]">{duration(v.ms)}</span>
          </li>
        ))}
      </ul>
    </Panel>
  );
}
