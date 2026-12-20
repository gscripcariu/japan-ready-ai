"use client";
import demo from "./demo-run.json";
import type { Project, RankingRow, Run } from "./types";

export const API = (process.env.NEXT_PUBLIC_API_URL || "").replace(/\/$/, "");
// Optional demo-level protection. NOTE: anything NEXT_PUBLIC_* is visible in the browser,
// so this only keeps casual visitors from triggering paid runs; it is not real authentication.
const API_KEY = process.env.NEXT_PUBLIC_API_KEY || "";
const KEY = "jra.currentRun";

export type Loaded = { project: Project | null; run: Run; source: "api" | "offline-demo"; apiError?: string };

function headers(json = false): HeadersInit {
  const h: Record<string, string> = {};
  if (json) h["Content-Type"] = "application/json";
  if (API_KEY) h["X-API-Key"] = API_KEY;
  return h;
}

/** Load the current run from the API; fall back to the bundled offline demo so the UI always works. */
export async function loadRun(runId?: string | null): Promise<Loaded> {
  const id = runId || (typeof window !== "undefined" ? localStorage.getItem(KEY) : null);
  let apiError: string | undefined;
  if (API && id) {
    try {
      const r = await fetch(`${API}/runs/${id}`, { cache: "no-store", headers: headers() });
      if (r.ok) {
        const run = (await r.json()) as Run;
        const p = await fetch(`${API}/projects/${run.project_id}`, { cache: "no-store", headers: headers() });
        return { run, project: p.ok ? ((await p.json()) as Project) : null, source: "api" };
      }
      if (r.status === 404) {
        const cached = cachedRun(id);
        if (cached) return { ...cached, source: "api" };
      }
      apiError = r.status === 404 ? "That run no longer exists on the server." : `API answered ${r.status}.`;
    } catch {
      apiError = "The API could not be reached.";
    }
  }
  return { run: demo.run as unknown as Run, project: demo.project as unknown as Project, source: "offline-demo", apiError };
}

export async function loadRanking(runId: string): Promise<RankingRow[] | null> {
  if (!API) return null;
  try {
    const r = await fetch(`${API}/runs/${runId}/ranking`, { cache: "no-store", headers: headers() });
    return r.ok ? ((await r.json()) as RankingRow[]) : null;
  } catch {
    return null;
  }
}

export function reportUrl(run: Run, source: Loaded["source"]): string {
  return source === "api" ? `${API}/runs/${run.id}/report.md` : "/demo-report.md";
}

/** Internal link that keeps the run context, so deep links work on any device. */
export function withRun(path: string, data: Loaded): string {
  if (data.source !== "api") return path;
  return `${path}${path.includes("?") ? "&" : "?"}run=${encodeURIComponent(data.run.id)}`;
}

/** A run created on a serverless host waits for the browser to start it (see POST /runs/{id}/execute). */
/** Browser copy of runs created here — a safety net while the server uses temporary storage. */
export function cacheRun(run: Run, project: Project | null) {
  try {
    sessionStorage.setItem(`jra.run.${run.id}`, JSON.stringify({ run, project }));
  } catch {
    /* storage full or blocked: ignore */
  }
}

function cachedRun(id: string): { run: Run; project: Project | null } | null {
  try {
    const raw = sessionStorage.getItem(`jra.run.${id}`);
    return raw ? JSON.parse(raw) : null;
  } catch {
    return null;
  }
}

export function markForExecution(run: Run) {
  if (run.status === "running" && run.steps.length === 0) sessionStorage.setItem(`jra.execute.${run.id}`, "1");
}

export function takeExecutionFlag(id: string): boolean {
  const key = `jra.execute.${id}`;
  const flagged = sessionStorage.getItem(key) === "1";
  sessionStorage.removeItem(key);
  return flagged;
}

export function rememberRun(id: string) {
  localStorage.setItem(KEY, id);
}

export async function post<T>(path: string, body?: unknown): Promise<T> {
  if (!API) throw new Error("No API configured (set NEXT_PUBLIC_API_URL). The offline demo is read-only.");
  const r = await fetch(`${API}${path}`, {
    method: "POST",
    headers: headers(true),
    body: body ? JSON.stringify(body) : undefined,
  });
  if (!r.ok) {
    const detail = await r.json().catch(() => ({}));
    throw new Error(typeof detail.detail === "string" ? detail.detail : `Request failed (${r.status})`);
  }
  return r.json() as Promise<T>;
}
