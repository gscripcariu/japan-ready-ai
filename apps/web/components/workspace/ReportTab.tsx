"use client";
import { useEffect, useState } from "react";
import { Callout, Icon, Spinner } from "@/components/ui";
import { api, errorText, loadOfflineReport } from "@/lib/api";
import { Markdown } from "@/lib/markdown";
import { isActive } from "@/lib/useJobWorkspace";
import type { Ctx } from "./shared";

export function ReportTab({ ctx }: { ctx: Ctx }) {
  const { ws, jobId, source } = ctx;
  const reportTask = ws.tasks.find((t) => t.kind === "report");
  const ready = source === "offline" || reportTask?.status === "done" || ws.job.status === "completed";
  const [md, setMd] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [nonce, setNonce] = useState(0);

  useEffect(() => {
    if (!ready) return;
    let alive = true;
    setErr(null);
    (source === "offline" ? loadOfflineReport() : api.report(jobId))
      .then((t) => alive && setMd(t))
      .catch((e) => alive && setErr(errorText(e)));
    return () => { alive = false; };
  }, [ready, source, jobId, nonce]);

  function download() {
    if (!md) return;
    const blob = new Blob([md], { type: "text/markdown;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    const slug = (ws.company?.name ?? "japan-ready").toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "");
    a.href = url;
    a.download = `${slug}-japan-report.md`;
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  if (!ready) {
    return (
      <div className="panel mx-auto max-w-2xl p-8 text-center">
        <Spinner label={isActive(ws.job.status) ? "The Report Writer runs last — the report appears when every agent has finished." : "No report for this job."} />
      </div>
    );
  }
  return (
    <div className="mx-auto max-w-4xl">
      <div className="no-print mb-4 flex flex-wrap items-center justify-between gap-3">
        <p className="text-[13px] text-[var(--ink-2)]">Markdown intelligence report — rendered safely; share it with partners or import it into your docs.</p>
        <div className="flex gap-2">
          <button className="btn btn-sm" onClick={() => window.print()} disabled={!md}><Icon name="print" /> Print</button>
          <button className="btn btn-primary btn-sm" onClick={download} disabled={!md}><Icon name="download" /> Download .md</button>
        </div>
      </div>
      {err ? (
        <div className="space-y-3">
          <Callout tone="danger" title="The report could not be loaded">{err}</Callout>
          <button className="btn btn-sm" onClick={() => setNonce((n) => n + 1)}><Icon name="refresh" /> Retry</button>
        </div>
      ) : !md ? (
        <div className="py-12 text-center"><Spinner label="Loading report…" /></div>
      ) : (
        <article className="print-area panel prose-report px-5 py-7 sm:px-12 sm:py-12">
          <Markdown source={md} />
        </article>
      )}
    </div>
  );
}
