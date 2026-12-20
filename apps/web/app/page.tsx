"use client";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { Callout, Icon, Panel, Spinner } from "@/components/ui";
import { OFFLINE_DEMO_JOB, api, errorText, workspaceHref } from "@/lib/api";
import { relative } from "@/lib/format";
import type { Job, Project } from "@/lib/types";

type Row = { project: Project; job: Job | null };

const FLOW = [
  { en: "Intake", ja: "受付", d: "Reads your site or form" },
  { en: "Product", ja: "商品分析", d: "Japan readiness & gaps" },
  { en: "Regulatory", ja: "規制", d: "Official sources only" },
  { en: "Pricing", ja: "価格", d: "Landed cost → shelf" },
  { en: "Buyers", ja: "バイヤー", d: "Evidence-checked dossiers" },
  { en: "Proposals", ja: "提案書", d: "Polite Japanese letters" },
  { en: "QA", ja: "品質保証", d: "Every claim labelled" },
];

export default function Home() {
  const router = useRouter();
  const [rows, setRows] = useState<Row[] | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [demoBusy, setDemoBusy] = useState(false);
  const [demoNote, setDemoNote] = useState<string | null>(null);

  useEffect(() => {
    let alive = true;
    (async () => {
      try {
        const projects = await api.listProjects();
        const sorted = [...projects].sort((a, b) => b.created_at.localeCompare(a.created_at)).slice(0, 8);
        const withJobs = await Promise.all(
          sorted.map(async (p) => {
            const last = p.job_ids[p.job_ids.length - 1];
            const job = last ? await api.getJob(last).catch(() => null) : null;
            return { project: p, job };
          }),
        );
        if (alive) setRows(withJobs);
      } catch (e) {
        if (alive) { setLoadError(errorText(e)); setRows([]); }
      }
    })();
    return () => { alive = false; };
  }, []);

  async function openDemo() {
    setDemoBusy(true);
    setDemoNote(null);
    try {
      const job = await api.demo();
      router.push(workspaceHref(job.id, "agents"));
    } catch {
      setDemoNote("API not reachable — opening the bundled offline demo.");
      router.push(workspaceHref(OFFLINE_DEMO_JOB));
    }
  }

  return (
    <div className="space-y-10">
      {/* Hero */}
      <section className="grid items-center gap-8 lg:grid-cols-[1.15fr_1fr]">
        <div>
          <div className="eyebrow flex items-center gap-2"><span className="h-px w-6 bg-[var(--shu)]" /> Market-entry intelligence · 日本市場参入</div>
          <h1 className="font-display mt-4 text-[34px] leading-[1.08] sm:text-[46px]">
            From a Romanian pantry<br className="hidden sm:block" /> to a <span className="text-[var(--shu)]">Japanese buyer</span>’s desk.
          </h1>
          <p className="mt-5 max-w-xl text-[16.5px] leading-relaxed text-[var(--ink-2)]">
            A team of AI agents reads your products, finds Japanese importers backed by verifiable public evidence, prices your
            shelf in yen and drafts polite Japanese proposals — and nothing is ever sent without your approval.
          </p>
          <div className="mt-7 flex flex-wrap gap-3">
            <Link href="/new" className="btn btn-primary px-5 py-3 text-[15px]">Start a market-entry analysis <Icon name="arrow" /></Link>
            <button className="btn px-5 py-3 text-[15px]" onClick={openDemo} disabled={demoBusy} aria-busy={demoBusy}>
              {demoBusy ? <Spinner label="Opening demo…" /> : <>Open illustrative demo</>}
            </button>
          </div>
          {demoNote && <p className="mt-3 text-sm text-[var(--ink-2)]" role="status">{demoNote}</p>}
          <dl className="mt-8 grid max-w-xl grid-cols-3 gap-4 border-t border-[var(--line)] pt-5 text-sm">
            <div><dt className="eyebrow">Evidence</dt><dd className="mt-1 text-[var(--ink-2)]">Verified by code, never by a model</dd></div>
            <div><dt className="eyebrow">Language</dt><dd className="mt-1 text-[var(--ink-2)]">Keigo letters with 【要確認】 guards</dd></div>
            <div><dt className="eyebrow">Control</dt><dd className="mt-1 text-[var(--ink-2)]">You approve; the platform never sends</dd></div>
          </dl>
        </div>

        <div className="panel relative overflow-hidden p-5 sm:p-6" aria-label="How the agents work">
          <div className="pointer-events-none absolute -right-10 -top-10 h-40 w-40 rounded-full bg-[var(--shu)] opacity-[0.08]" />
          <div className="eyebrow">The agent pipeline</div>
          <ol className="mt-4 space-y-0">
            {FLOW.map((f, i) => (
              <li key={f.en} className="relative flex items-start gap-3 pb-3 last:pb-0">
                {i < FLOW.length - 1 && <span className="absolute left-[13px] top-7 h-[calc(100%-18px)] w-px bg-[var(--line-2)]" aria-hidden="true" />}
                <span className={`grid h-7 w-7 shrink-0 place-items-center rounded-full border text-[11px] font-semibold ${i === 4 ? "border-[var(--shu)] bg-[var(--shu)] text-white" : "border-[var(--line-2)] bg-[var(--card)] text-[var(--ink-2)]"}`}>{i + 1}</span>
                <div className="flex min-w-0 flex-1 items-baseline justify-between gap-3">
                  <div className="min-w-0">
                    <div className="text-[14px] font-semibold">{f.en} <span className="jp ml-1 text-[12.5px] font-normal text-[var(--ink-3)]">{f.ja}</span></div>
                    <div className="text-[12.5px] text-[var(--ink-2)]">{f.d}</div>
                  </div>
                </div>
              </li>
            ))}
          </ol>
          <div className="mt-5 flex flex-wrap gap-1.5 border-t border-[var(--line)] pt-4">
            <span className="badge badge-dot b-verified">Verified</span>
            <span className="badge badge-dot b-inferred">AI inference</span>
            <span className="badge badge-dot b-unknown">Needs verification</span>
            <span className="badge badge-dot b-rejected">Rejected</span>
          </div>
        </div>
      </section>

      {/* Projects */}
      <Panel eyebrow="Workspace" title="Recent analyses" right={<Link href="/new" className="btn btn-sm"><Icon name="plus" /> New</Link>}>
        {rows === null ? (
          <div className="py-6"><Spinner label="Loading projects…" /></div>
        ) : loadError ? (
          <Callout tone="info" title="The analysis server is not reachable from here">
            {loadError} You can still explore the{" "}
            <Link href={workspaceHref(OFFLINE_DEMO_JOB)}>bundled illustrative demo</Link> — it runs entirely in your browser.
          </Callout>
        ) : rows.length === 0 ? (
          <div className="flex flex-col items-start gap-3 py-4 text-sm text-[var(--ink-2)] sm:flex-row sm:items-center sm:justify-between">
            <span>No analyses yet. Start with your website or a product list — the first run takes a minute or two.</span>
            <Link href="/new" className="btn btn-primary btn-sm">Start the first analysis</Link>
          </div>
        ) : (
          <ul className="divide-y divide-[var(--line)]">
            {rows.map(({ project, job }) => <ProjectRow key={project.id} project={project} job={job} />)}
          </ul>
        )}
      </Panel>
    </div>
  );
}

function ProjectRow({ project, job }: Row) {
  const name = project.company?.name ?? project.website_url ?? "Untitled producer";
  const products = project.company?.products ?? [];
  const status = job?.status;
  const pctDone = job && job.progress.total ? Math.round((100 * (job.progress.done + job.progress.failed)) / job.progress.total) : 0;
  const statusCls = status === "completed" ? "b-verified" : status === "failed" ? "b-rejected" : status ? "b-unknown" : "b-neutral";
  const inner = (
    <div className="flex flex-col gap-2 py-3.5 sm:flex-row sm:items-center sm:gap-4">
      <div className="min-w-0 flex-1">
        <div className="flex flex-wrap items-center gap-2">
          <span className="truncate font-medium">{name}</span>
          {project.company?.is_illustrative && <span className="badge b-inferred">Illustrative</span>}
          {job && <span className={`badge ${job.mode === "live" ? "b-ink" : "b-neutral"}`}>{job.mode}</span>}
        </div>
        <div className="mt-0.5 truncate text-[13px] text-[var(--ink-2)]">
          {products.length ? products.map((p) => p.name).join(" · ") : project.website_url ? `Website: ${project.website_url}` : "No products yet"}
        </div>
      </div>
      <div className="flex items-center gap-3 text-[13px] text-[var(--ink-3)]">
        {status && (status === "running" || status === "queued") ? (
          <span className="flex items-center gap-2"><span className="badge b-unknown"><span className="anim-pulse h-1.5 w-1.5 rounded-full bg-[var(--ai)]" />{pctDone}%</span></span>
        ) : status ? (
          <span className={`badge ${statusCls}`}>{status}</span>
        ) : (
          <span className="badge b-neutral">no job</span>
        )}
        <span className="whitespace-nowrap">{relative(project.created_at)}</span>
        {job && <Icon name="arrow" className="hidden text-[var(--ink-3)] sm:block" />}
      </div>
    </div>
  );
  return (
    <li>
      {job ? (
        <Link href={workspaceHref(job.id)} className="-mx-2 block rounded-md px-2 hover:bg-[var(--paper-2)]">{inner}</Link>
      ) : (
        <div className="-mx-2 px-2">{inner}</div>
      )}
    </li>
  );
}
