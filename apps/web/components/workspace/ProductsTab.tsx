"use client";
import { useEffect, useMemo, useState, type FormEvent } from "react";
import { Callout, Empty, ExternalLink, Icon, Panel, PriorityChip, Ring, Spinner, StatusBadge } from "@/components/ui";
import { api, errorText } from "@/lib/api";
import { hostOf, yen } from "@/lib/format";
import { calculateLandedCostOffline } from "@/lib/offline";
import type { LandedCostInput, LandedCostScenario, ProductView, RegulatoryChecklist, SpecSheet } from "@/lib/types";
import type { Ctx } from "./shared";

export function ProductsTab({ ctx }: { ctx: Ctx }) {
  const { ws, params, setParam } = ctx;
  const key = params.get("product") ?? ws.products[0]?.key;
  const product = ws.products.find((p) => p.key === key) ?? ws.products[0];
  if (!product) return <Empty title="No products yet" icon="box">The Intake agent is preparing the product list.</Empty>;

  return (
    <div className="space-y-6">
      {ws.products.length > 1 && (
        <div role="tablist" aria-label="Products" className="flex flex-wrap gap-2">
          {ws.products.map((p, i) => (
            <button key={p.key} role="tab" aria-selected={p.key === product.key} onClick={() => setParam("product", p.key)}
              className={`flex items-center gap-2.5 rounded-lg border px-3 py-2 text-left text-[13.5px] transition-colors ${p.key === product.key ? "border-[var(--ink)] bg-[var(--ink)] text-[var(--paper)]" : "border-[var(--line-2)] bg-[var(--card)] hover:border-[var(--ink-3)]"}`}>
              <span className={`num grid h-6 w-6 place-items-center rounded-full text-[11px] font-bold ${p.key === product.key ? "bg-[var(--shu)] text-white" : "bg-[var(--paper-2)] text-[var(--ink-2)]"}`}>{i + 1}</span>
              <span className="max-w-[16rem] truncate font-medium">{p.input.name}</span>
              {p.intel && <span className={`num text-[12px] ${p.key === product.key ? "text-[var(--paper-3)]" : "text-[var(--ink-3)]"}`}>{p.intel.readiness_score}</span>}
            </button>
          ))}
        </div>
      )}
      <ProductDetail key={product.key} product={product} ctx={ctx} />
    </div>
  );
}

function ProductDetail({ product, ctx }: { product: ProductView; ctx: Ctx }) {
  const { intel, input } = product;
  const priceSource = product.pricing?.exw_price_source ?? (input.exw_price_eur != null ? "producer" : "default");
  const priceText = input.exw_price_eur != null
    ? `EXW ${input.exw_price_eur.toFixed(2)} € per unit`
    : input.price_range_eur;
  return (
    <div className="grid min-w-0 gap-6 xl:grid-cols-[minmax(0,1fr)_minmax(0,1fr)]">
      <Panel eyebrow={`Product ${product.key.toUpperCase()} · ${input.category}`} title={input.name} className="xl:col-span-2">
        <div className="grid gap-6 md:grid-cols-[auto_minmax(0,1fr)_minmax(0,1fr)]">
          <div className="flex flex-row items-center gap-4 md:flex-col md:items-start">
            {intel ? <Ring value={intel.readiness_score} size={96} stroke={8} label="Japan readiness" /> : <Spinner label="Analysing" />}
            <div>
              <div className="eyebrow">Japan readiness</div>
              <div className="mt-1 max-w-[10rem] text-[12px] text-[var(--ink-3)]">Internal estimate, not a market verdict</div>
            </div>
          </div>
          <div className="min-w-0">
            <p className="text-[14px] leading-relaxed text-[var(--ink-2)]">{input.description}</p>
            {intel && (
              <>
                <h3 className="eyebrow mt-4">Proposed positioning</h3>
                <p className="mt-1 text-[14px] leading-relaxed">{intel.japan_positioning}</p>
                <div className="mt-3 flex flex-wrap gap-1.5">
                  {intel.target_channels.map((c) => <span key={c} className="badge b-neutral">{c.replace("_", " ")}</span>)}
                </div>
              </>
            )}
            <dl className="mt-4 grid grid-cols-2 gap-x-4 gap-y-2 text-[13px]">
              <div>
                <dt className="text-[var(--ink-3)]">Price</dt>
                <dd className={priceText ? "" : "text-[var(--ink-3)] italic"}>
                  {priceText || "not given"}
                  <span className={`badge ml-1.5 align-middle ${priceSource === "producer" ? "b-neutral" : "b-inferred"}`}>
                    {priceSource === "producer" ? "price from producer" : "default assumption"}
                  </span>
                </dd>
              </div>
              {([["Shelf life", input.shelf_life], ["MOQ", input.min_order_quantity], ["Packaging", input.packaging]] as const).map(([k, v]) => (
                <div key={k}><dt className="text-[var(--ink-3)]">{k}</dt><dd className={v ? "" : "text-[var(--ink-3)] italic"}>{v || "not given"}</dd></div>
              ))}
            </dl>
          </div>
          <div className="min-w-0">
            {intel ? (
              <>
                <h3 className="eyebrow">Gaps to close</h3>
                <ul className="mt-2 space-y-1.5">
                  {intel.readiness_gaps.map((g) => (
                    <li key={g} className="flex items-start gap-2 text-[13.5px]"><span className="mt-[7px] h-1.5 w-1.5 shrink-0 rounded-full bg-[var(--shu)]" />{g}</li>
                  ))}
                </ul>
                <h3 className="eyebrow mt-4">Differentiators</h3>
                <ul className="mt-2 space-y-1.5">
                  {intel.differentiators.map((g) => (
                    <li key={g} className="flex items-start gap-2 text-[13.5px]"><span className="mt-0.5 text-[var(--matcha)]"><Icon name="check" size={14} /></span>{g}</li>
                  ))}
                </ul>
                {intel.assumptions.length > 0 && <p className="mt-3 text-[12px] text-[var(--ink-3)]">Assumes: {intel.assumptions.join(" ")}</p>}
              </>
            ) : <Spinner label="Product Analyst is working…" />}
          </div>
        </div>
      </Panel>

      <Regulatory reg={product.regulatory} />
      <Market product={product} />
      <Pricing product={product} ctx={ctx} />
      <SpecSheetView sheet={product.specsheet} />
    </div>
  );
}

function Regulatory({ reg }: { reg?: RegulatoryChecklist | null }) {
  const order = { blocker: 0, important: 1, check: 2 } as const;
  return (
    <Panel eyebrow="Regulatory navigator · 規制" title="Import & labelling checklist" className="xl:col-span-2"
      right={reg && <span className="text-[12.5px] text-[var(--ink-2)]">{reg.items.filter((i) => i.priority === "blocker").length} blockers · {reg.items.length} items</span>}>
      {!reg ? <Empty title="Checklist pending" icon="shield" /> : (
        <>
          <ul className="grid gap-3 md:grid-cols-2">
            {[...reg.items].sort((a, b) => order[a.priority] - order[b.priority]).map((it, i) => (
              <li key={i} className="flex flex-col rounded-lg border border-[var(--line)] bg-[var(--card)] p-4">
                <div className="flex flex-wrap items-center gap-2">
                  <PriorityChip priority={it.priority} />
                  <span className="text-[12px] text-[var(--ink-3)]">{it.authority}</span>
                </div>
                <h3 className="mt-2 text-[14.5px] font-semibold leading-snug">{it.topic}</h3>
                <p className="mt-1 text-[13.5px] leading-relaxed text-[var(--ink-2)]">{it.requirement_summary}</p>
                <p className="mt-2 text-[12.5px] text-[var(--ink-3)]"><span className="font-medium text-[var(--ink-2)]">Applies because:</span> {it.applies_because}</p>
                <div className="mt-auto flex flex-wrap items-center justify-between gap-2 pt-3">
                  {it.official_source_url ? <ExternalLink href={it.official_source_url}>Official source · {hostOf(it.official_source_url)}</ExternalLink> : <span className="text-[12px] text-[var(--ink-3)]">No official link in the knowledge base</span>}
                  <span className="badge b-unknown">Needs human verification</span>
                </div>
              </li>
            ))}
          </ul>
          <p className="mt-4 flex items-start gap-2 text-[12.5px] text-[var(--ink-3)]"><Icon name="info" size={14} className="mt-0.5" />{reg.disclaimer}</p>
        </>
      )}
    </Panel>
  );
}

function Market({ product }: { product: ProductView }) {
  const m = product.market;
  return (
    <Panel eyebrow="Market researcher · 市場" title="Market evidence" className="xl:col-span-2">
      {!m ? <Empty title="Market research pending" /> : (
        <div className="grid min-w-0 gap-6 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.3fr)]">
          <div className="min-w-0">
          <p className="text-[14px] leading-relaxed">{m.sector_summary}</p>
          <div className="mt-3 flex flex-wrap gap-1.5">{m.channels.map((c) => <span key={c} className="badge b-neutral">{c.replace("_", " ")}</span>)}</div>
          {m.risks.length > 0 && (
            <>
              <h3 className="eyebrow mt-5">Risks</h3>
              <ul className="mt-2 space-y-1.5">{m.risks.map((r) => <li key={r} className="flex items-start gap-2 text-[13.5px]"><span className="mt-0.5 text-[var(--ochre)]"><Icon name="alert" size={14} /></span>{r}</li>)}</ul>
            </>
          )}
          </div>
          <ul className="min-w-0 space-y-2.5">
            {m.observations.map((o) => (
              <li key={o.id} className="rounded-lg border border-[var(--line)] bg-[var(--card)] p-3">
                <div className="flex flex-wrap items-start justify-between gap-2">
                  <span className="min-w-0 flex-1 text-[13.5px] font-medium leading-snug">{o.claim}</span>
                  <StatusBadge status={o.status} />
                </div>
                {o.excerpt && <blockquote className="mt-2 border-l-2 border-[var(--line-2)] pl-3 text-[12.5px] italic text-[var(--ink-2)]">{o.excerpt}</blockquote>}
                <div className="mt-1.5 flex flex-wrap gap-x-3 text-[12px] text-[var(--ink-3)]">
                  {o.source_url && <ExternalLink href={o.source_url}>{o.source_title || hostOf(o.source_url)}</ExternalLink>}
                  {o.note && <span>{o.note}</span>}
                </div>
              </li>
            ))}
          </ul>
        </div>
      )}
    </Panel>
  );
}

// ---------------------------------------------------------------------------
// Pricing calculator
// ---------------------------------------------------------------------------
const PRICE_FIELDS: { k: keyof LandedCostInput; label: string; unit: string; step: string; group: string; int?: boolean }[] = [
  { k: "exw_price_eur", label: "EXW price / unit", unit: "€", step: "0.1", group: "Shipment" },
  { k: "units", label: "Units in shipment", unit: "pcs", step: "1", group: "Shipment", int: true },
  { k: "freight_eur_total", label: "Freight + export handling", unit: "€", step: "50", group: "Shipment" },
  { k: "insurance_pct", label: "Insurance", unit: "%", step: "0.1", group: "Shipment" },
  { k: "tariff_pct", label: "Import duty", unit: "%", step: "0.1", group: "Japan" },
  { k: "import_costs_jpy_total", label: "Clearance, labels, inland", unit: "¥", step: "1000", group: "Japan" },
  { k: "consumption_tax_pct", label: "Consumption tax", unit: "%", step: "1", group: "Japan" },
  { k: "fx_eur_jpy", label: "EUR → JPY", unit: "¥/€", step: "0.5", group: "Japan" },
  { k: "importer_margin_pct", label: "Importer margin", unit: "%", step: "1", group: "Margins" },
  { k: "wholesale_margin_pct", label: "Wholesale margin", unit: "%", step: "1", group: "Margins" },
  { k: "retail_margin_pct", label: "Retail margin", unit: "%", step: "1", group: "Margins" },
];

const DEFAULT_INPUT: LandedCostInput = {
  exw_price_eur: 7, units: 1200, freight_eur_total: 1800, insurance_pct: 0.5, tariff_pct: 0, consumption_tax_pct: 8,
  import_costs_jpy_total: 150000, importer_margin_pct: 25, wholesale_margin_pct: 10, retail_margin_pct: 35, fx_eur_jpy: 160,
};

function Pricing({ product, ctx }: { product: ProductView; ctx: Ctx }) {
  const initial = product.pricing?.input ?? { ...DEFAULT_INPUT, fx_eur_jpy: ctx.ws.project.settings.fx_eur_jpy };
  const [form, setForm] = useState<Record<string, string>>(() => Object.fromEntries(Object.entries(initial).map(([k, v]) => [k, String(v)])));
  const [scenario, setScenario] = useState<LandedCostScenario | null>(product.pricing ?? null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [offlineCalc, setOfflineCalc] = useState(false);
  useEffect(() => {
    if (product.pricing && !scenario) setScenario(product.pricing);
  }, [product.pricing, scenario]);

  const invalid = useMemo(() => {
    const bad: Record<string, boolean> = {};
    for (const f of PRICE_FIELDS) {
      const v = Number(form[f.k]);
      const positive = f.k === "exw_price_eur" || f.k === "units" || f.k === "fx_eur_jpy";
      if (form[f.k] === "" || Number.isNaN(v) || (positive ? v <= 0 : v < 0) || (f.int && !Number.isInteger(v))) bad[f.k] = true;
    }
    return bad;
  }, [form]);

  async function calc(e?: FormEvent) {
    e?.preventDefault();
    if (Object.keys(invalid).length) { setErr("Fix the highlighted fields."); return; }
    const input = Object.fromEntries(PRICE_FIELDS.map((f) => [f.k, Number(form[f.k])])) as unknown as LandedCostInput;
    setBusy(true);
    setErr(null);
    try {
      if (ctx.source === "offline") {
        setScenario(calculateLandedCostOffline(input, product.input.name));
        setOfflineCalc(true);
      } else {
        setScenario(await api.pricing(input, product.input.name));
        setOfflineCalc(false);
      }
    } catch (ex) {
      setErr(errorText(ex));
    } finally {
      setBusy(false);
    }
  }

  const groups = ["Shipment", "Japan", "Margins"];
  const source = scenario?.exw_price_source ?? (product.input.exw_price_eur != null ? "producer" : "default");
  return (
    <Panel eyebrow="Pricing analyst · 価格" title="Landed cost → shelf price" className="xl:col-span-2"
      right={
        <span className="flex flex-wrap items-center gap-1.5">
          <span className={`badge ${source === "producer" ? "b-neutral" : "b-inferred"}`}>
            {source === "producer" ? "price from producer" : "default assumption"}
          </span>
          <span className="badge b-inferred">Estimate</span>
        </span>
      }>
      <div className="grid min-w-0 gap-6 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.25fr)]">
        <form onSubmit={calc} className="min-w-0" aria-label="Pricing inputs">
          {groups.map((g) => (
            <fieldset key={g} className="mb-4">
              <legend className="eyebrow mb-2">{g}</legend>
              <div className="grid grid-cols-2 gap-3">
                {PRICE_FIELDS.filter((f) => f.group === g).map((f) => (
                  <label key={f.k} className="block min-w-0">
                    <span className="mb-1 block truncate text-[12.5px] font-medium text-[var(--ink-2)]">{f.label}</span>
                    <span className="relative block">
                      <input type="number" inputMode="decimal" step={f.step} className="input num pr-12" value={form[f.k]}
                        aria-invalid={!!invalid[f.k]} onChange={(e) => setForm({ ...form, [f.k]: e.target.value })} />
                      <span className="pointer-events-none absolute right-3 top-1/2 -translate-y-1/2 text-[12px] text-[var(--ink-3)]">{f.unit}</span>
                    </span>
                  </label>
                ))}
              </div>
            </fieldset>
          ))}
          <div className="flex flex-wrap items-center gap-3">
            <button type="submit" className="btn btn-primary" disabled={busy}>{busy ? <Spinner label="Calculating…" /> : <><Icon name="refresh" /> Recalculate</>}</button>
            {product.pricing && (
              <button type="button" className="btn btn-ghost btn-sm" onClick={() => { setForm(Object.fromEntries(Object.entries(product.pricing!.input).map(([k, v]) => [k, String(v)]))); setScenario(product.pricing!); setOfflineCalc(false); }}>
                Reset to agent scenario
              </button>
            )}
          </div>
          {err && <p className="mt-2 text-[13px] font-medium text-[var(--shu)]" role="alert">{err}</p>}
        </form>

        <div className="min-w-0" aria-live="polite">
          {!scenario ? (
            <Empty title="Run the calculator" icon="yen">Enter an EXW price and press Recalculate.</Empty>
          ) : <Waterfall s={scenario} offline={offlineCalc} />}
        </div>
      </div>
    </Panel>
  );
}

function Waterfall({ s, offline }: { s: LandedCostScenario; offline: boolean }) {
  const total = s.shelf_price_jpy || 1;
  let cum = 0;
  const marks = [
    { label: "Landed", v: s.landed_cost_jpy },
    { label: "Importer", v: s.importer_price_jpy },
    { label: "Wholesale", v: s.wholesale_price_jpy },
  ];
  return (
    <div>
      <div className="flex flex-wrap items-end justify-between gap-4 rounded-lg bg-[var(--sumi)] p-5 text-[var(--paper)]">
        <div>
          <div className="text-[11px] font-semibold uppercase tracking-[0.16em] text-[#bdb5a6]">Estimated shelf price · 店頭価格</div>
          <div className="font-display num mt-2 text-[44px] leading-none">{yen(s.shelf_price_jpy)}</div>
          <div className="mt-2 text-[12.5px] text-[#bdb5a6]">incl. consumption tax · {s.shelf_price_multiple.toFixed(2)}× the EXW price in yen</div>
        </div>
        <dl className="grid grid-cols-3 gap-4 text-[12px]">
          {marks.map((m) => <div key={m.label}><dt className="text-[#a69e90]">{m.label}</dt><dd className="num mt-0.5 text-[15px] font-semibold">{yen(m.v)}</dd></div>)}
        </dl>
      </div>
      <ol className="mt-4 space-y-1.5" aria-label="Cost build-up per unit">
        {s.lines.map((l, i) => {
          // Subtotal rows (CIF, landed cost, selling prices) are running totals, not extra costs:
          // draw them from zero and continue the waterfall from their value.
          const isSubtotal = /subtotal|selling price|wholesale price|price before tax|shelf price/i.test(l.label);
          const left = isSubtotal ? 0 : Math.min(100, (cum / total) * 100);
          const w = Math.min(100 - left, Math.max(0.4, (l.jpy_per_unit / total) * 100));
          cum = isSubtotal ? l.jpy_per_unit : cum + l.jpy_per_unit;
          const isMargin = /margin/i.test(l.label);
          const isTax = /tax/i.test(l.label) && !isSubtotal;
          const color = isSubtotal ? "var(--ink-3)" : isTax ? "var(--ai)" : isMargin ? "var(--ochre)" : i === 0 ? "var(--ink)" : "var(--shu)";
          return (
            <li key={l.label} className="grid grid-cols-[minmax(0,9.5rem)_minmax(0,1fr)_4.5rem] items-center gap-3 text-[12.5px] sm:grid-cols-[minmax(0,12rem)_minmax(0,1fr)_5rem]">
              <span className="min-w-0"><span className="block truncate font-medium">{l.label}</span>{l.note && <span className="block truncate text-[11px] text-[var(--ink-3)]">{l.note}</span>}</span>
              <span className="relative h-5 rounded bg-[var(--paper-2)]">
                <span className="absolute inset-y-0 rounded" style={{ left: `${left}%`, width: `${w}%`, background: color }} />
              </span>
              <span className="num text-right font-medium">{yen(l.jpy_per_unit)}</span>
            </li>
          );
        })}
        <li className="grid grid-cols-[minmax(0,9.5rem)_minmax(0,1fr)_4.5rem] items-center gap-3 border-t border-[var(--line)] pt-2 text-[13px] font-semibold sm:grid-cols-[minmax(0,12rem)_minmax(0,1fr)_5rem]">
          <span>Shelf price</span>
          <span className="h-5 rounded bg-[var(--ink)]" />
          <span className="num text-right">{yen(s.shelf_price_jpy)}</span>
        </li>
      </ol>
      <div className="mt-3 flex flex-wrap gap-3 text-[11.5px] text-[var(--ink-3)]">
        {[["var(--ink)", "Producer"], ["var(--shu)", "Logistics & import"], ["var(--ochre)", "Channel margins"], ["var(--ai)", "Tax"]].map(([c, l]) => (
          <span key={l} className="inline-flex items-center gap-1.5"><span className="h-2 w-2 rounded-sm" style={{ background: c }} />{l}</span>
        ))}
      </div>
      <ul className="mt-4 space-y-1 text-[12.5px] text-[var(--ink-2)]">
        {s.assumptions.map((a) => <li key={a}>· {a}</li>)}
      </ul>
      {offline && <Callout tone="info" className="mt-3">Calculated in your browser (offline demo). With the API connected, the server-side pricing model is used.</Callout>}
    </div>
  );
}

// ---------------------------------------------------------------------------
// 商品規格書
// ---------------------------------------------------------------------------
function SpecSheetView({ sheet }: { sheet?: SpecSheet | null }) {
  const today = new Date();
  const toConfirm = sheet?.fields.filter((f) => f.status === "to_confirm").length ?? 0;
  return (
    <Panel eyebrow="Spec sheet writer · 規格書" title="商品規格書 — product specification sheet" className="xl:col-span-2"
      right={sheet && <button className="btn btn-sm" onClick={() => window.print()}><Icon name="print" /> Print</button>}>
      {!sheet ? <Empty title="Spec sheet pending" icon="doc" /> : (
        <>
          {toConfirm > 0 && (
            <p className="mb-4 text-[13px] text-[var(--ink-2)]">
              <mark className="placeholder">要確認</mark> marks {toConfirm} fields the producer or importer must confirm before sharing.
            </p>
          )}
          <div className="print-area mx-auto max-w-3xl border border-[var(--ink)] bg-white p-5 text-[var(--ink)] shadow-[0_1px_0_var(--line)] sm:p-8">
            <div className="flex flex-col gap-2 border-b-2 border-[var(--ink)] pb-3 sm:flex-row sm:items-start sm:justify-between sm:gap-4">
              <div>
                <div className="jp whitespace-nowrap text-[22px] font-bold leading-tight tracking-[0.2em] sm:text-[26px] sm:tracking-[0.3em]">商品規格書</div>
                <div className="mt-1 text-[11px] uppercase tracking-[0.18em] text-[var(--ink-3)]">Product specification sheet · draft</div>
              </div>
              <div className="jp shrink-0 text-[12px] leading-relaxed sm:text-right">
                作成日：{today.getFullYear()}年{today.getMonth() + 1}月{today.getDate()}日<br />版数：第1版（下書き）
              </div>
            </div>
            <div className="jp mt-4 text-[18px] font-semibold leading-snug">{sheet.product_name_ja}</div>
            <div className="text-[12.5px] text-[var(--ink-2)]">{sheet.product_name_en}</div>
            <table className="mt-4 w-full border-collapse text-[13.5px]">
              <tbody>
                {sheet.fields.map((f) => (
                  <tr key={f.label_en}>
                    <th scope="row" className="w-[38%] border border-[var(--ink-3)] bg-[var(--paper-2)] px-3 py-2 text-left align-top font-normal">
                      <span className="jp block font-semibold leading-snug">{f.label_ja}</span>
                      <span className="block text-[11px] text-[var(--ink-3)]">{f.label_en}</span>
                    </th>
                    <td className={`border border-[var(--ink-3)] px-3 py-2 align-top ${f.status === "to_confirm" ? "bg-[var(--shu-soft)]" : ""}`}>
                      <span className="jp leading-relaxed">{f.value}</span>
                      {f.status === "to_confirm" && !f.value.includes("要確認") && <span className="ml-2 inline-block rounded-sm border border-[var(--shu)] px-1 text-[11px] font-semibold text-[var(--shu)]">要確認</span>}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
            {sheet.notes.length > 0 && (
              <div className="mt-4 text-[12px] leading-relaxed text-[var(--ink-2)]">
                <div className="jp font-semibold">備考 · Notes</div>
                <ul className="mt-1 list-disc pl-5">{sheet.notes.map((n) => <li key={n}>{n}</li>)}</ul>
              </div>
            )}
            <div className="mt-6 flex justify-end">
              <div className="grid h-16 w-16 place-items-center rounded-full border-2 border-[var(--shu)] text-[11px] font-bold text-[var(--shu)] opacity-80"><span className="jp">下書</span></div>
            </div>
          </div>
        </>
      )}
    </Panel>
  );
}
