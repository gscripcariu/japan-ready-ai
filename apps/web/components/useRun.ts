"use client";
import { useEffect, useState } from "react";

/** Read one query-string value on the client (works with static export). */
export function useQueryParam(name: string): string | null {
  const [v, setV] = useState<string | null>(null);
  useEffect(() => setV(new URLSearchParams(window.location.search).get(name)), [name]);
  return v;
}
import { cacheRun, loadRun, post, rememberRun, takeExecutionFlag, type Loaded } from "@/lib/api";
import type { Run } from "@/lib/types";

/**
 * Loads the current run and, while it is still running, polls every 2 seconds for live progress.
 * On serverless hosting the dashboard also starts the analysis itself (one long request it keeps open).
 */
export function useRun(): Loaded | null {
  const [data, setData] = useState<Loaded | null>(null);
  useEffect(() => {
    let cancelled = false;
    let timer: ReturnType<typeof setTimeout> | undefined;
    const id = new URLSearchParams(window.location.search).get("run");
    if (id) rememberRun(id);
    let started = false;
    const tick = async () => {
      const loaded = await loadRun(id);
      if (cancelled) return;
      setData(loaded);
      const run = loaded.run;
      if (loaded.source === "api" && run.status === "running") {
        if (!started && run.steps.length === 0 && takeExecutionFlag(run.id)) {
          started = true;
          post<Run>(`/runs/${run.id}/execute`).then(
            (done) => {
              cacheRun(done, loaded.project);
              if (!cancelled) setData((d) => (d ? { ...d, run: done } : d));
            },
            (err: Error) => !cancelled && setData((d) => (d ? { ...d, apiError: err.message } : d)),
          );
        }
        timer = setTimeout(tick, 2000);
      }
    };
    tick();
    return () => {
      cancelled = true;
      if (timer) clearTimeout(timer);
    };
  }, []);
  return data;
}
