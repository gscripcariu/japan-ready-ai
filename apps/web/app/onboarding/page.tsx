"use client";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { Panel } from "@/components/ui";
import { API, cacheRun, markForExecution, post, rememberRun } from "@/lib/api";
import type { Project, Run } from "@/lib/types";

const FIELDS: { key: string; label: string; hint?: string; area?: boolean; product?: boolean }[] = [
  { key: "name", label: "Company name" },
  { key: "description", label: "Company profile", area: true, hint: "What you make, where, for whom." },
  { key: "website", label: "Website (optional)" },
  { key: "export_objectives", label: "Export objective", hint: "e.g. one importer for a 2027 test order" },
  { key: "p_name", label: "Product name", product: true },
  { key: "p_category", label: "Category", product: true, hint: "honey, cheese, wine, preserves…" },
  { key: "p_description", label: "Product description", product: true, area: true },
  { key: "p_certifications", label: "Certifications (comma-separated)", product: true },
  { key: "p_shelf_life", label: "Shelf life", product: true },
  { key: "p_price", label: "Indicative export price (EXW/FOB)", product: true },
];

export default function Onboarding() {
  const router = useRouter();
  const [v, setV] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const set = (k: string, val: string) => setV((s) => ({ ...s, [k]: val }));

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true); setErr(null);
    try {
      const project = await post<Project>("/projects", {
        company: {
          name: v.name, description: v.description, website: v.website || null,
          export_objectives: v.export_objectives || "Find a first Japanese importer or distributor.",
          products: [{
            name: v.p_name, category: v.p_category, description: v.p_description,
            certifications: (v.p_certifications || "").split(",").map((s) => s.trim()).filter(Boolean),
            shelf_life: v.p_shelf_life || null, price_range_eur: v.p_price || null,
          }],
        },
      });
      const run = await post<Run>(`/projects/${project.id}/runs`);
      cacheRun(run, project);
      markForExecution(run);
      rememberRun(run.id);
      router.push(`/?run=${run.id}`);
    } catch (e) {
      setErr((e as Error).message); setBusy(false);
    }
  }

  async function demo() {
    setBusy(true); setErr(null);
    try {
      const run = await post<Run>("/demo");
      markForExecution(run);
      if (run.status === "completed") cacheRun(run, null);
      rememberRun(run.id);
      router.push(`/?run=${run.id}`);
    } catch (e) { setErr((e as Error).message); setBusy(false); }
  }

  return (
    <div className="mx-auto max-w-3xl">
      <div className="eyebrow">Company onboarding</div>
      <h1 className="mb-2 mt-1 text-3xl font-semibold">Tell us about your product</h1>
      <p className="mb-6 text-sm text-[var(--ink-2)]">
        The agents will assess Japan-readiness, find and research prospective buyers, rank them and draft Japanese proposals
        for your approval. Nothing is ever sent automatically.
      </p>
      {!API && <p className="mb-4 rounded border border-[var(--shu)] p-3 text-sm">No API connected — set NEXT_PUBLIC_API_URL to run the agents.</p>}
      <form onSubmit={submit} className="space-y-6">
        {[false, true].map((product) => (
          <Panel key={String(product)} eyebrow={product ? "Step 2" : "Step 1"} title={product ? "Your first product" : "Your company"}>
            <div className="grid gap-4">
              {FIELDS.filter((f) => !!f.product === product).map((f) => (
                <label key={f.key} className="block text-sm">
                  <span className="mb-1 block font-medium">{f.label}</span>
                  {f.area ? <textarea rows={3} value={v[f.key] || ""} onChange={(e) => set(f.key, e.target.value)} />
                          : <input value={v[f.key] || ""} onChange={(e) => set(f.key, e.target.value)} />}
                  {f.hint && <span className="mt-1 block text-xs text-[var(--ink-2)]">{f.hint}</span>}
                </label>
              ))}
            </div>
          </Panel>
        ))}
        {err && <p className="text-sm text-[var(--shu)]" role="alert">{err}</p>}
        <p className="text-xs text-[var(--ink-2)]">Required: company name and profile, product name, category and description.</p>
        <div className="flex flex-wrap gap-3">
          <button className="btn btn-primary" disabled={busy || !v.name || !v.description || !v.p_name || !v.p_category || !v.p_description}>{busy ? "Agents working…" : "Run Japan-Ready analysis"}</button>
          <button type="button" className="btn btn-ghost" disabled={busy} onClick={demo}>Run the illustrative demo</button>
        </div>
      </form>
    </div>
  );
}
