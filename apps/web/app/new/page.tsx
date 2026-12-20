"use client";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useId, useState, type FormEvent, type ReactNode } from "react";
import { Callout, Icon, Panel, SegmentedControl, Spinner } from "@/components/ui";
import { api, errorText, workspaceHref } from "@/lib/api";
import type { CompanyProfile, ProductInput, ProjectCreate } from "@/lib/types";

type Mode = "website" | "manual";
type ProductRow = { id: number; name: string; category: string; description: string; certifications: string; price: string; exw: string; shelf: string; moq: string; packaging: string };
type Errors = Record<string, string>;

const CATEGORIES = ["honey", "cheese", "charcuterie", "wine", "spirits", "preserves", "confectionery", "oils", "bakery", "other"];
let rowId = 1;
const emptyRow = (): ProductRow => ({ id: rowId++, name: "", category: "honey", description: "", certifications: "", price: "", exw: "", shelf: "", moq: "", packaging: "" });

export default function NewAnalysis() {
  const router = useRouter();
  const [mode, setMode] = useState<Mode>("website");
  const [url, setUrl] = useState("");
  const [company, setCompany] = useState({ name: "", description: "", country: "Romania", website: "", objectives: "Find a first Japanese importer or distributor.", illustrative: false });
  const [rows, setRows] = useState<ProductRow[]>([emptyRow()]);
  const [settings, setSettings] = useState({ max_prospects: "12", top_proposals: "3", fx: "160" });
  const [errors, setErrors] = useState<Errors>({});
  const [submitError, setSubmitError] = useState<string | null>(null);
  const [busy, setBusy] = useState<null | "project" | "job">(null);

  const setRow = (id: number, patch: Partial<ProductRow>) => setRows((rs) => rs.map((r) => (r.id === id ? { ...r, ...patch } : r)));

  function fillExample() {
    setCompany({ name: "Carpathia Craft Foods (illustrative)", description: "Illustrative family producer of raw honey from the Carpathian foothills, selling in Romania and Germany.", country: "Romania", website: "", objectives: "Sign one Japanese importer for a 2027 gift-season test order.", illustrative: true });
    setRows([
      { id: rowId++, name: "Raw Carpathian Acacia Honey 250 g", category: "honey", description: "Single-origin raw acacia honey, slow to crystallise, glass jar, batch-traceable.", certifications: "HACCP (to confirm)", price: "EXW 6–8 € per jar", exw: "7", shelf: "24 months", moq: "1 pallet", packaging: "250 g glass jar, gift box option" },
      { id: rowId++, name: "Linden Blossom Honey 400 g", category: "honey", description: "Raw linden honey with a fresh, mentholated note; creamed texture.", certifications: "EU organic (to confirm)", price: "EXW 7–9 € per jar", exw: "", shelf: "24 months", moq: "", packaging: "400 g glass jar" },
    ]);
  }

  function validate(): Errors {
    const e: Errors = {};
    if (mode === "website") {
      const v = url.trim();
      if (!v) e.url = "Enter your website address.";
      else {
        try {
          const u = new URL(/^https?:\/\//i.test(v) ? v : `https://${v}`);
          if (!u.hostname.includes(".")) e.url = "This does not look like a public website address.";
        } catch { e.url = "This does not look like a valid web address."; }
      }
    } else {
      if (!company.name.trim()) e.name = "Company name is required.";
      if (company.description.trim().length < 10) e.description = "Describe the company in at least one sentence.";
      rows.forEach((r) => {
        if (!r.name.trim()) e[`p${r.id}.name`] = "Product name is required.";
        if (r.description.trim().length < 5) e[`p${r.id}.description`] = "Add a short description.";
        if (r.exw.trim()) {
          const exw = Number(r.exw);
          if (!Number.isFinite(exw) || exw <= 0 || exw > 100000) e[`p${r.id}.exw`] = "Enter a positive EUR amount, e.g. 7.50.";
        }
      });
    }
    const mp = Number(settings.max_prospects);
    if (!Number.isInteger(mp) || mp < 1 || mp > 40) e.max_prospects = "Between 1 and 40.";
    const tp = Number(settings.top_proposals);
    if (!Number.isInteger(tp) || tp < 1 || tp > 10) e.top_proposals = "Between 1 and 10.";
    else if (Number.isInteger(mp) && tp > mp) e.top_proposals = "Cannot exceed the number of prospects.";
    const fx = Number(settings.fx);
    if (!(fx > 0) || fx > 1000) e.fx = "Enter a positive rate, e.g. 160.";
    return e;
  }

  async function submit(ev: FormEvent) {
    ev.preventDefault();
    setSubmitError(null);
    const e = validate();
    setErrors(e);
    if (Object.keys(e).length) {
      const first = Object.keys(e)[0];
      document.getElementById(`f-${first}`)?.focus();
      return;
    }
    const body: ProjectCreate = {
      settings: { max_prospects: Number(settings.max_prospects), top_proposals: Number(settings.top_proposals), fx_eur_jpy: Number(settings.fx), target_channels: [], language: "en" },
    };
    if (mode === "website") {
      const v = url.trim();
      body.website_url = /^https?:\/\//i.test(v) ? v : `https://${v}`;
    } else {
      const products: ProductInput[] = rows.map((r) => ({
        name: r.name.trim(), description: r.description.trim(), category: r.category,
        certifications: r.certifications.split(/[,;]/).map((s) => s.trim()).filter(Boolean),
        price_range_eur: r.price.trim() || null, exw_price_eur: r.exw.trim() ? Number(r.exw) : null,
        shelf_life: r.shelf.trim() || null,
        min_order_quantity: r.moq.trim() || null, packaging: r.packaging.trim() || null,
      }));
      const c: CompanyProfile = {
        name: company.name.trim(), country: company.country.trim() || "Romania", sector: "Premium food",
        description: company.description.trim(), website: company.website.trim() || null,
        export_objectives: company.objectives.trim() || "Find a first Japanese importer or distributor.",
        is_illustrative: company.illustrative, products,
      };
      body.company = c;
      if (c.website) body.website_url = /^https?:\/\//i.test(c.website) ? c.website : `https://${c.website}`;
    }
    try {
      setBusy("project");
      const project = await api.createProject(body);
      setBusy("job");
      const job = await api.startJob(project.id);
      router.push(workspaceHref(job.id, "agents"));
    } catch (err) {
      setSubmitError(errorText(err));
      setBusy(null);
    }
  }

  return (
    <div className="mx-auto max-w-4xl">
      <Link href="/" className="inline-flex items-center gap-1.5 text-sm text-[var(--ink-2)] hover:text-[var(--ink)]"><Icon name="back" /> Projects</Link>
      <div className="mt-3 flex flex-wrap items-end justify-between gap-3">
        <div>
          <div className="eyebrow">New analysis · 新規分析</div>
          <h1 className="font-display mt-2 text-[32px] leading-tight">Tell the agents about your company</h1>
          <p className="mt-2 max-w-2xl text-[15px] text-[var(--ink-2)]">
            Give us your website and our agents will read it, or describe your products yourself. Either way, you review
            everything before anything leaves the platform.
          </p>
        </div>
      </div>

      <form onSubmit={submit} noValidate className="mt-7 space-y-5" aria-describedby={submitError ? "submit-error" : undefined}>
        <Panel>
          <div className="flex flex-wrap items-center justify-between gap-3">
            <SegmentedControl<Mode> label="How should we learn about your products?" value={mode} onChange={(m) => { setMode(m); setErrors({}); }}
              options={[{ value: "website", label: <><Icon name="globe" /> Read my website</> }, { value: "manual", label: <><Icon name="edit" /> Enter manually</> }]} />
            {mode === "manual" && <button type="button" className="btn btn-sm btn-ghost" onClick={fillExample}><Icon name="spark" /> Fill with an illustrative example</button>}
          </div>

          {mode === "website" ? (
            <div className="mt-6">
              <Field id="url" label="Company website" error={errors.url} hint="Our Intake agent reads several pages (home, products, about) and extracts your company profile and product list. You can correct it later.">
                <div className="relative">
                  <span className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-[var(--ink-3)]"><Icon name="globe" /></span>
                  <input id="f-url" className="input pl-9" inputMode="url" autoComplete="url" placeholder="www.your-company.ro" value={url}
                    onChange={(e) => setUrl(e.target.value)} aria-invalid={!!errors.url} aria-describedby="h-url e-url" />
                </div>
              </Field>
              <div className="mt-4 grid gap-3 text-[13px] text-[var(--ink-2)] sm:grid-cols-3">
                {["Public pages only — no logins", "Given data always wins over extracted data", "Takes ~1–2 minutes"].map((t) => (
                  <div key={t} className="flex items-start gap-2"><span className="mt-0.5 text-[var(--matcha)]"><Icon name="check" /></span>{t}</div>
                ))}
              </div>
            </div>
          ) : (
            <div className="mt-6 space-y-6">
              <div className="grid gap-4 sm:grid-cols-2">
                <Field id="name" label="Company name" error={errors.name} required>
                  <input id="f-name" className="input" value={company.name} onChange={(e) => setCompany({ ...company, name: e.target.value })} aria-invalid={!!errors.name} aria-describedby="e-name" autoComplete="organization" />
                </Field>
                <Field id="country" label="Country">
                  <input id="f-country" className="input" value={company.country} onChange={(e) => setCompany({ ...company, country: e.target.value })} />
                </Field>
                <div className="sm:col-span-2">
                  <Field id="description" label="What does the company do?" error={errors.description} required>
                    <textarea id="f-description" rows={3} className="input" value={company.description} onChange={(e) => setCompany({ ...company, description: e.target.value })} aria-invalid={!!errors.description} aria-describedby="e-description" />
                  </Field>
                </div>
                <Field id="website" label="Website (optional)" hint="If given, the Intake agent also reads it.">
                  <input id="f-website" className="input" inputMode="url" value={company.website} onChange={(e) => setCompany({ ...company, website: e.target.value })} aria-describedby="h-website" />
                </Field>
                <Field id="objectives" label="Export objective">
                  <input id="f-objectives" className="input" value={company.objectives} onChange={(e) => setCompany({ ...company, objectives: e.target.value })} />
                </Field>
              </div>
              <label className="flex items-start gap-2.5 text-sm">
                <input type="checkbox" className="mt-0.5 h-4 w-4 accent-[var(--shu)]" checked={company.illustrative} onChange={(e) => setCompany({ ...company, illustrative: e.target.checked })} />
                <span>This is an illustrative / test company <span className="text-[var(--ink-3)]">(the workspace will be labelled as such)</span></span>
              </label>

              <div>
                <div className="flex items-center justify-between">
                  <h2 className="text-[15px] font-semibold">Products <span className="font-normal text-[var(--ink-3)]">· the first is used for buyer discovery</span></h2>
                </div>
                <ol className="mt-3 space-y-3">
                  {rows.map((r, idx) => (
                    <li key={r.id} className="panel-quiet p-4">
                      <div className="mb-3 flex items-center justify-between">
                        <span className="text-[13px] font-semibold">
                          Product {idx + 1} {idx === 0 && <span className="badge b-ink ml-1">Primary</span>}
                        </span>
                        {rows.length > 1 && (
                          <button type="button" className="btn btn-ghost btn-sm" onClick={() => setRows((rs) => rs.filter((x) => x.id !== r.id))} aria-label={`Remove product ${idx + 1}`}>
                            <Icon name="x" /> Remove
                          </button>
                        )}
                      </div>
                      <div className="grid gap-3 sm:grid-cols-[2fr_1fr]">
                        <Field id={`p${r.id}.name`} label="Name" error={errors[`p${r.id}.name`]} required>
                          <input id={`f-p${r.id}.name`} className="input" value={r.name} onChange={(e) => setRow(r.id, { name: e.target.value })} aria-invalid={!!errors[`p${r.id}.name`]} />
                        </Field>
                        <Field id={`p${r.id}.category`} label="Category">
                          <select id={`f-p${r.id}.category`} className="input" value={r.category} onChange={(e) => setRow(r.id, { category: e.target.value })}>
                            {CATEGORIES.map((c) => <option key={c} value={c}>{c}</option>)}
                          </select>
                        </Field>
                        <div className="sm:col-span-2">
                          <Field id={`p${r.id}.description`} label="Description" error={errors[`p${r.id}.description`]} required>
                            <input id={`f-p${r.id}.description`} className="input" value={r.description} onChange={(e) => setRow(r.id, { description: e.target.value })} aria-invalid={!!errors[`p${r.id}.description`]} />
                          </Field>
                        </div>
                      </div>
                      <details className="group mt-3">
                        <summary className="cursor-pointer list-none text-[13px] font-medium text-[var(--ai)] [&::-webkit-details-marker]:hidden">
                          <span className="group-open:hidden">+ Price, shelf life, certifications, packaging</span>
                          <span className="hidden group-open:inline">− Fewer details</span>
                        </summary>
                        <div className="mt-3 grid gap-3 sm:grid-cols-2">
                          <Field id={`p${r.id}.exw`} label="Ex-works price (EUR, optional)" error={errors[`p${r.id}.exw`]} hint="Per unit. If given, the pricing agent uses it instead of the price range.">
                            <input id={`f-p${r.id}.exw`} type="number" inputMode="decimal" step="0.01" min={0} className="input num" placeholder="7.50" value={r.exw}
                              onChange={(e) => setRow(r.id, { exw: e.target.value })} aria-invalid={!!errors[`p${r.id}.exw`]} aria-describedby={`h-p${r.id}.exw e-p${r.id}.exw`} />
                          </Field>
                          <Field id={`p${r.id}.price`} label="EXW price range (EUR)"><input id={`f-p${r.id}.price`} className="input" placeholder="EXW 6–8 € per jar" value={r.price} onChange={(e) => setRow(r.id, { price: e.target.value })} /></Field>
                          <Field id={`p${r.id}.shelf`} label="Shelf life"><input id={`f-p${r.id}.shelf`} className="input" placeholder="24 months" value={r.shelf} onChange={(e) => setRow(r.id, { shelf: e.target.value })} /></Field>
                          <Field id={`p${r.id}.certs`} label="Certifications" hint="Comma-separated"><input id={`f-p${r.id}.certs`} className="input" placeholder="HACCP, EU organic" value={r.certifications} onChange={(e) => setRow(r.id, { certifications: e.target.value })} /></Field>
                          <Field id={`p${r.id}.moq`} label="Minimum order"><input id={`f-p${r.id}.moq`} className="input" placeholder="1 pallet" value={r.moq} onChange={(e) => setRow(r.id, { moq: e.target.value })} /></Field>
                          <div className="sm:col-span-2"><Field id={`p${r.id}.pack`} label="Packaging"><input id={`f-p${r.id}.pack`} className="input" placeholder="250 g glass jar" value={r.packaging} onChange={(e) => setRow(r.id, { packaging: e.target.value })} /></Field></div>
                        </div>
                      </details>
                    </li>
                  ))}
                </ol>
                {rows.length < 8 && (
                  <button type="button" className="btn btn-sm mt-3" onClick={() => setRows((rs) => [...rs, emptyRow()])}><Icon name="plus" /> Add product</button>
                )}
              </div>
            </div>
          )}
        </Panel>

        <Panel eyebrow="Settings" title="Scope of the analysis">
          <div className="grid gap-4 sm:grid-cols-3">
            <Field id="max_prospects" label="Prospects to research" error={errors.max_prospects} hint="1–40 companies">
              <input id="f-max_prospects" type="number" min={1} max={40} className="input num" value={settings.max_prospects} onChange={(e) => setSettings({ ...settings, max_prospects: e.target.value })} aria-invalid={!!errors.max_prospects} />
            </Field>
            <Field id="top_proposals" label="Proposals to draft" error={errors.top_proposals} hint="For the best-ranked prospects">
              <input id="f-top_proposals" type="number" min={1} max={10} className="input num" value={settings.top_proposals} onChange={(e) => setSettings({ ...settings, top_proposals: e.target.value })} aria-invalid={!!errors.top_proposals} />
            </Field>
            <Field id="fx" label="EUR → JPY rate" error={errors.fx} hint="Used for pricing; editable later">
              <input id="f-fx" type="number" step="0.1" min={1} className="input num" value={settings.fx} onChange={(e) => setSettings({ ...settings, fx: e.target.value })} aria-invalid={!!errors.fx} />
            </Field>
          </div>
        </Panel>

        {submitError && <div id="submit-error"><Callout tone="danger" title="The analysis could not be started">{submitError}</Callout></div>}

        <div className="flex flex-col-reverse items-stretch gap-3 sm:flex-row sm:items-center sm:justify-between">
          <p className="text-[13px] text-[var(--ink-3)]">Agents never contact anyone. Proposals stay drafts until you approve them.</p>
          <button type="submit" className="btn btn-primary px-5 py-3 text-[15px]" disabled={!!busy} aria-busy={!!busy}>
            {busy ? <Spinner label={busy === "project" ? "Creating project…" : "Starting agents…"} /> : <>Start analysis <Icon name="arrow" /></>}
          </button>
        </div>
      </form>
    </div>
  );
}

function Field({ id, label, error, hint, required, children }: { id: string; label: string; error?: string; hint?: string; required?: boolean; children: ReactNode }) {
  const uid = useId();
  return (
    <div data-field={uid}>
      <label htmlFor={`f-${id}`} className="field-label">
        {label} {required && <span className="text-[var(--shu)]" aria-hidden="true">*</span>}
      </label>
      {children}
      {hint && !error && <p id={`h-${id}`} className="field-hint">{hint}</p>}
      {error && <p id={`e-${id}`} className="mt-1 text-[12.5px] font-medium text-[var(--shu)]" role="alert">{error}</p>}
    </div>
  );
}
