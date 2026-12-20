"use client";
// Job driver (CONTRACTS §5):
//  * poll GET /jobs/{id}/workspace every 2 s while job.status is queued/running;
//  * if GET /health says client_executes (serverless hosting), also call POST /jobs/{id}/tick in a loop —
//    strictly one request at a time — until the job finishes;
//  * job id "demo" loads the bundled, clearly-labelled offline workspace without any network call.
import { useCallback, useEffect, useRef, useState } from "react";
import { ApiError, OFFLINE_DEMO_JOB, api, errorText, loadOfflineWorkspace } from "./api";
import type { Health, Job, JobStatus, Workspace } from "./types";

export type Source = "api" | "offline";

export interface JobWorkspaceState {
  ws: Workspace | null;
  source: Source;
  loading: boolean;
  /** Fatal: nothing to show. */
  error: string | null;
  unreachable: boolean;
  /** Non-fatal problem while a job is running (poll or tick hiccup). */
  warning: string | null;
  health: Health | null;
  /** True while this browser is executing the job via /tick. */
  driving: boolean;
  lastUpdated: number | null;
}

const ACTIVE: JobStatus[] = ["queued", "running"];
export const isActive = (s?: JobStatus | null) => !!s && ACTIVE.includes(s);
const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms));

export function useJobWorkspace(jobId: string | null) {
  const [state, setState] = useState<JobWorkspaceState>({
    ws: null, source: "api", loading: true, error: null, unreachable: false, warning: null,
    health: null, driving: false, lastUpdated: null,
  });
  const [reloadKey, setReloadKey] = useState(0);
  const refreshRef = useRef<() => Promise<void>>(async () => {});

  useEffect(() => {
    if (!jobId) {
      setState((s) => ({ ...s, loading: false, error: "No job selected." }));
      return;
    }
    let alive = true;
    const ctrl = new AbortController();
    setState((s) => ({ ...s, loading: true, error: null, warning: null }));

    if (jobId === OFFLINE_DEMO_JOB) {
      loadOfflineWorkspace()
        .then((ws) => alive && setState((s) => ({ ...s, ws, source: "offline", loading: false, error: null, lastUpdated: Date.now() })))
        .catch((e) => alive && setState((s) => ({ ...s, loading: false, error: errorText(e) })));
      refreshRef.current = async () => {};
      return () => { alive = false; };
    }

    let status: JobStatus | null = null;
    let pollFailures = 0;

    const fetchWorkspace = async (): Promise<Workspace | null> => {
      try {
        const ws = await api.workspace(jobId, ctrl.signal);
        if (!alive) return null;
        status = ws.job.status;
        pollFailures = 0;
        setState((s) => ({ ...s, ws, source: "api", loading: false, error: null, unreachable: false, warning: null, lastUpdated: Date.now() }));
        return ws;
      } catch (e) {
        if (!alive || ctrl.signal.aborted) return null;
        pollFailures++;
        const unreachable = e instanceof ApiError && e.unreachable;
        setState((s) =>
          s.ws
            ? { ...s, warning: `Live updates paused: ${errorText(e)} Retrying…` }
            : { ...s, loading: false, error: errorText(e), unreachable },
        );
        return null;
      }
    };
    refreshRef.current = async () => { await fetchWorkspace(); };

    const pollLoop = async () => {
      while (alive) {
        await sleep(2000);
        if (!alive) return;
        const ws = await fetchWorkspace();
        if (ws && !isActive(ws.job.status)) return;
        if (!ws && pollFailures >= 30) return; // ~1 min of failures: stop, the UI offers a retry
      }
    };

    const tickLoop = async () => {
      setState((s) => ({ ...s, driving: true }));
      let failures = 0;
      while (alive && (status === null || isActive(status))) {
        try {
          const job: Job = await api.tick(jobId, 25, ctrl.signal);
          if (!alive) return;
          failures = 0;
          status = job.status;
          setState((s) => (s.ws ? { ...s, ws: { ...s.ws, job }, warning: null } : s));
        } catch (e) {
          if (!alive || ctrl.signal.aborted) return;
          failures++;
          if (failures >= 5) {
            setState((s) => ({ ...s, driving: false, warning: `The browser stopped driving this job: ${errorText(e)} Reload to resume — finished work is kept.` }));
            return;
          }
          setState((s) => ({ ...s, warning: `Agent step failed to start (${errorText(e)}). Retrying…` }));
          await sleep(1500 * failures);
        }
      }
      if (alive) setState((s) => ({ ...s, driving: false }));
      // one last fetch so the final state is shown immediately
      if (alive) await fetchWorkspace();
    };

    (async () => {
      const first = await fetchWorkspace();
      if (!alive || !first || !isActive(first.job.status)) return;
      const health = await api.health(ctrl.signal).catch(() => null);
      if (!alive) return;
      setState((s) => ({ ...s, health }));
      if (health?.client_executes) void tickLoop();
      void pollLoop();
    })();

    return () => {
      alive = false;
      ctrl.abort();
    };
  }, [jobId, reloadKey]);

  /** Local, optimistic edit of the workspace (also used by the offline demo). */
  const update = useCallback((fn: (ws: Workspace) => Workspace) => {
    setState((s) => (s.ws ? { ...s, ws: fn(s.ws) } : s));
  }, []);
  const refresh = useCallback(() => refreshRef.current(), []);
  const reload = useCallback(() => setReloadKey((k) => k + 1), []);

  return { ...state, update, refresh, reload };
}

export type JobWorkspace = ReturnType<typeof useJobWorkspace>;
