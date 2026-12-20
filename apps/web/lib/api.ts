// Typed client for the v2 HTTP API (docs/v2/CONTRACTS.md §4).
// The base URL comes from NEXT_PUBLIC_API_URL (e.g. "/api" when the API is served same-origin).
import type {
  ApproveBody, BuyerResponse, CopilotAnswer, Health, Job, LandedCostInput, LandedCostScenario, Event,
  Project, ProjectCreate, Proposal, ResponseBody, Workspace,
} from "./types";

export const API_BASE = (process.env.NEXT_PUBLIC_API_URL ?? "/api").replace(/\/$/, "");
// NEXT_PUBLIC_* is visible in the browser: this keeps casual visitors from triggering paid runs; it is not real auth.
const API_KEY = process.env.NEXT_PUBLIC_API_KEY || "";

/** Job id used for the bundled offline demo (no network). */
export const OFFLINE_DEMO_JOB = "demo";

export class ApiError extends Error {
  status: number; // 0 = network failure / API unreachable
  constructor(message: string, status: number) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
  get unreachable() {
    return this.status === 0 || this.status === 502 || this.status === 503 || this.status === 504;
  }
}

function headers(json: boolean): HeadersInit {
  const h: Record<string, string> = { Accept: "application/json" };
  if (json) h["Content-Type"] = "application/json";
  if (API_KEY) h["X-API-Key"] = API_KEY;
  return h;
}

function detailMessage(body: unknown, status: number): string {
  if (body && typeof body === "object" && "detail" in body) {
    const d = (body as { detail: unknown }).detail;
    if (typeof d === "string") return d;
    if (Array.isArray(d)) {
      return d
        .map((x) => (x && typeof x === "object" && "msg" in x ? String((x as { msg: unknown }).msg) : JSON.stringify(x)))
        .join("; ");
    }
  }
  if (status === 401 || status === 403) return "This action needs a valid API key.";
  if (status === 404) return "Not found on the server.";
  if (status === 429) return "Rate limit reached — please wait a little and try again.";
  return `The server answered ${status}.`;
}

async function request<T>(
  method: "GET" | "POST",
  path: string,
  body?: unknown,
  opts: { text?: boolean; signal?: AbortSignal; timeoutMs?: number } = {},
): Promise<T> {
  const ctrl = new AbortController();
  const timeout = setTimeout(() => ctrl.abort(), opts.timeoutMs ?? 30000);
  const onAbort = () => ctrl.abort();
  opts.signal?.addEventListener("abort", onAbort);
  let r: Response;
  try {
    r = await fetch(`${API_BASE}${path}`, {
      method,
      headers: headers(body !== undefined),
      body: body !== undefined ? JSON.stringify(body) : undefined,
      cache: "no-store",
      signal: ctrl.signal,
    });
  } catch (e) {
    if (opts.signal?.aborted) throw e;
    throw new ApiError(ctrl.signal.aborted ? "The API took too long to answer." : "The API could not be reached.", 0);
  } finally {
    clearTimeout(timeout);
    opts.signal?.removeEventListener("abort", onAbort);
  }
  if (!r.ok) {
    const isJson = (r.headers.get("content-type") || "").includes("json");
    if (!isJson && (r.status === 404 || r.status === 405)) {
      // A static host (no API mounted) answers /api/* with its own 404 page.
      throw new ApiError(`No analysis API answers at “${API_BASE || "/"}”.`, 0);
    }
    const parsed = isJson ? await r.json().catch(() => null) : null;
    throw new ApiError(detailMessage(parsed, r.status), r.status);
  }
  const ct = r.headers.get("content-type") || "";
  if (opts.text) return (await r.text()) as T;
  if (!ct.includes("json")) {
    // e.g. a static host answering /api/* with index.html
    throw new ApiError("The API answered with something other than JSON — is it deployed at this address?", 0);
  }
  return (await r.json()) as T;
}

const enc = encodeURIComponent;

export const api = {
  health: (signal?: AbortSignal) => request<Health>("GET", "/health", undefined, { signal, timeoutMs: 8000 }),
  createProject: (body: ProjectCreate) => request<Project>("POST", "/projects", body),
  listProjects: () => request<Project[]>("GET", "/projects"),
  getProject: (id: string) => request<Project>("GET", `/projects/${enc(id)}`),
  startJob: (projectId: string) => request<Job>("POST", `/projects/${enc(projectId)}/jobs`, {}),
  tick: (jobId: string, budget = 25, signal?: AbortSignal) =>
    request<Job>("POST", `/jobs/${enc(jobId)}/tick?budget=${budget}`, {}, { signal, timeoutMs: (budget + 35) * 1000 }),
  getJob: (jobId: string) => request<Job>("GET", `/jobs/${enc(jobId)}`),
  workspace: (jobId: string, signal?: AbortSignal) =>
    request<Workspace>("GET", `/jobs/${enc(jobId)}/workspace?events=200`, undefined, { signal }),
  events: (jobId: string, after = 0) => request<Event[]>("GET", `/jobs/${enc(jobId)}/events?after=${after}`),
  report: (jobId: string) => request<string>("GET", `/jobs/${enc(jobId)}/report.md`, undefined, { text: true }),
  copilot: (jobId: string, question: string) =>
    request<CopilotAnswer>("POST", `/jobs/${enc(jobId)}/copilot`, { question }, { timeoutMs: 60000 }),
  pricing: (input: LandedCostInput, productName: string) =>
    request<LandedCostScenario>("POST", `/pricing/calculate?product_name=${enc(productName)}`, input),
  approve: (jobId: string, prospectId: string, body: ApproveBody) =>
    request<Proposal>("POST", `/jobs/${enc(jobId)}/proposals/${enc(prospectId)}/approve`, body),
  respond: (jobId: string, prospectId: string, body: ResponseBody) =>
    request<BuyerResponse>("POST", `/jobs/${enc(jobId)}/proposals/${enc(prospectId)}/response`, body),
  demo: () => request<Job>("POST", "/demo", {}),
};

export function errorText(e: unknown): string {
  if (e instanceof ApiError) return e.message;
  if (e instanceof Error) return e.message;
  return "Something went wrong.";
}

export function workspaceHref(jobId: string, tab?: string) {
  return `/w?job=${enc(jobId)}${tab ? `&tab=${enc(tab)}` : ""}`;
}

/** Bundled offline demo (illustrative). Loaded lazily so it stays out of the main bundle. */
export async function loadOfflineWorkspace(): Promise<Workspace> {
  const mod = await import("./demo-workspace.json");
  return structuredClone(mod.default as unknown as Workspace);
}

export async function loadOfflineReport(): Promise<string> {
  const r = await fetch("/demo-report.md", { cache: "no-store" });
  if (!r.ok) throw new Error("The bundled demo report is missing.");
  return r.text();
}
