// Browser-side fallbacks used ONLY by the bundled offline demo (no API). Every result is labelled as such in the UI.
import type { Citation, CopilotAnswer, LandedCostInput, LandedCostScenario, Workspace } from "./types";

const r1 = (v: number) => Math.round(v * 10) / 10;
const yen = (v: number) => `¥${Math.round(v).toLocaleString("en-US")}`;

/** Mirror of core/pricing.py: margins are on the SELLING price (price = cost ÷ (1 − margin)). */
export function calculateLandedCostOffline(input: LandedCostInput, productName: string): LandedCostScenario {
  const fx = input.fx_eur_jpy;
  const exw = input.exw_price_eur * fx;
  const freight = (input.freight_eur_total * fx) / input.units;
  const insurance = ((exw + freight) * input.insurance_pct) / 100;
  const cif = exw + freight + insurance;
  const duty = (cif * input.tariff_pct) / 100;
  const importCosts = input.import_costs_jpy_total / input.units;
  const landed = cif + duty + importCosts;
  for (const [name, m] of [["Importer", input.importer_margin_pct], ["Wholesale", input.wholesale_margin_pct],
    ["Retail", input.retail_margin_pct]] as const) {
    if (m >= 95) throw new Error(`${name} margin must be below 95% (margin is on the selling price).`);
  }
  const onPrice = (cost: number, marginPct: number) => cost / (1 - marginPct / 100);
  const importer = onPrice(landed, input.importer_margin_pct);
  const wholesale = onPrice(importer, input.wholesale_margin_pct);
  const retail = onPrice(wholesale, input.retail_margin_pct);
  const tax = (retail * input.consumption_tax_pct) / 100;
  const shelf = retail + tax;
  return {
    product_name: productName,
    input,
    lines: [
      { label: "EXW price", jpy_per_unit: r1(exw), note: `${input.exw_price_eur.toFixed(2)} € × ${fx}` },
      { label: "Freight & export handling", jpy_per_unit: r1(freight), note: `${input.freight_eur_total} € ÷ ${input.units} units` },
      { label: "Insurance", jpy_per_unit: r1(insurance), note: `${input.insurance_pct} % of goods + freight` },
      { label: "Import duty", jpy_per_unit: r1(duty), note: `${input.tariff_pct} % — confirm EPA rate` },
      { label: "Clearance, inspection, labels, inland", jpy_per_unit: r1(importCosts), note: `${yen(input.import_costs_jpy_total)} per shipment` },
      { label: "Importer margin", jpy_per_unit: r1(importer - landed), note: `${input.importer_margin_pct} % of importer selling price` },
      { label: "Wholesale margin", jpy_per_unit: r1(wholesale - importer), note: `${input.wholesale_margin_pct} %` },
      { label: "Retail margin", jpy_per_unit: r1(retail - wholesale), note: `${input.retail_margin_pct} %` },
      { label: "Consumption tax", jpy_per_unit: r1(tax), note: `${input.consumption_tax_pct} %` },
    ],
    landed_cost_jpy: r1(landed),
    importer_price_jpy: r1(importer),
    wholesale_price_jpy: r1(wholesale),
    shelf_price_jpy: r1(shelf),
    shelf_price_multiple: Math.round((shelf / exw) * 100) / 100,
    assumptions: [
      "Computed in your browser for the offline demo — connect the API for the server-side model.",
      "Margins are orientation values, not quotes from any buyer.",
    ],
    exw_price_source: "default",
    is_estimate: true,
  };
}

/** Tiny keyword retrieval over the bundled workspace so the Copilot tab works offline. Never invents facts. */
export function copilotOffline(ws: Workspace, question: string): CopilotAnswer {
  const q = question.toLowerCase();
  const words = q.split(/[^a-z0-9\u3040-\u30ff\u4e00-\u9faf]+/).filter((w) => w.length > 2);
  const hits: { score: number; text: string; cite: Citation }[] = [];
  const consider = (text: string, cite: Citation) => {
    const t = text.toLowerCase();
    const score = words.reduce((n, w) => n + (t.includes(w) ? 1 : 0), 0);
    if (score > 0) hits.push({ score, text, cite });
  };
  for (const p of ws.products) {
    if (p.pricing)
      consider(
        `${p.input.name} price shelf landed cost yen estimate: shelf ≈ ${yen(p.pricing.shelf_price_jpy)}, landed ≈ ${yen(p.pricing.landed_cost_jpy)} (${p.pricing.shelf_price_multiple}× EXW).`,
        { ref: `pricing:${p.key}`, label: `Pricing · ${p.input.name}` },
      );
    if (p.intel)
      consider(`${p.input.name} readiness score ${p.intel.readiness_score}/100; gaps: ${p.intel.readiness_gaps.join("; ")}.`, {
        ref: `product_intel:${p.key}`,
        label: `Readiness · ${p.input.name}`,
      });
    for (const it of p.regulatory?.items ?? [])
      consider(`${it.topic} (${it.authority}, ${it.priority}) regulatory rule: ${it.requirement_summary}`, {
        ref: `regulatory:${p.key}`,
        label: it.topic,
        url: it.official_source_url ?? null,
      });
  }
  for (const pv of ws.prospects) {
    for (const ev of pv.dossier?.evidence ?? [])
      consider(`${pv.candidate.name} buyer prospect: ${ev.claim}`, {
        ref: ev.id,
        label: `${pv.candidate.name.split(" — ")[0]} · ${ev.claim}`,
        url: ev.source_url ?? null,
        status: ev.status,
      });
    if (pv.match)
      consider(`${pv.candidate.name} best buyer score ${pv.match.score} tier ${pv.match.tier} shortlist rank.`, {
        ref: `match:${pv.candidate.id}`,
        label: `Match · ${pv.candidate.name.split(" — ")[0]}`,
      });
  }
  for (const a of ws.next_actions)
    consider(`Next action priority ${a.priority}: ${a.action}`, { ref: "next_actions:main", label: "Next actions" });

  hits.sort((a, b) => b.score - a.score);
  const top = hits.slice(0, 4);
  if (!top.length) {
    return {
      question,
      answer:
        "The workspace holds no evidence that answers this question. I won't guess — try asking about pricing, readiness, regulations, buyers or next actions.",
      citations: [],
      grounded: false,
      mode: "mock",
    };
  }
  return {
    question,
    answer: `From the workspace (offline demo, keyword retrieval):\n\n${top.map((h) => `• ${h.text}`).join("\n")}`,
    citations: top.map((h) => h.cite),
    grounded: true,
    mode: "mock",
  };
}
