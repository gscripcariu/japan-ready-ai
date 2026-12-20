"""Transparent landed-cost and shelf-price model (EXW Romania → Japanese retail shelf).

Every number is plain arithmetic on the inputs; nothing is looked up or predicted. The result is an
*estimate* (``is_estimate`` is the literal ``True``) meant to support a first price conversation.

Chain, per retail unit (all in JPY):

    EXW            = exw_price_eur × fx
    freight        = freight_eur_total × fx ÷ units
    insurance      = (EXW + freight) × insurance_pct
    CIF            = EXW + freight + insurance                  (customs value basis)
    duty           = CIF × tariff_pct
    import costs   = import_costs_jpy_total ÷ units             (clearance, inspection, labelling, inland)
    LANDED         = CIF + duty + import costs                  (importer's duty-paid cost)
    importer price = LANDED ÷ (1 − importer_margin)             (margins are on the SELLING price)
    wholesale      = importer price ÷ (1 − wholesale_margin)
    retail (excl.) = wholesale ÷ (1 − retail_margin)
    shelf price    = retail (excl.) × (1 + consumption_tax)
    multiple       = shelf price ÷ EXW

Import consumption tax paid at customs is normally creditable for the importer, so it is not part of the
cost chain; only the consumer-facing consumption tax on the shelf price is shown.
"""
from __future__ import annotations

from typing import Literal

from core.contracts import CostLine, LandedCostInput, LandedCostScenario

MAX_MARGIN_PCT = 95.0  # a margin on selling price of 100% or more has no finite price


def _margin_price(cost: float, margin_pct: float, name: str) -> float:
    if margin_pct >= MAX_MARGIN_PCT:
        raise ValueError(f"{name} margin must be below {MAX_MARGIN_PCT:.0f}% (margin is on the selling price).")
    return cost / (1 - margin_pct / 100)


def _r(v: float) -> float:
    return round(v, 2)


def calculate(inp: LandedCostInput, product_name: str,
              exw_price_source: Literal["producer", "default"] = "default") -> LandedCostScenario:
    """Compute the landed cost and shelf price for one retail unit. Raises ValueError for a margin ≥ 95%."""
    fx = inp.fx_eur_jpy
    exw = inp.exw_price_eur * fx
    freight = inp.freight_eur_total * fx / inp.units
    insurance = (exw + freight) * inp.insurance_pct / 100
    cif = exw + freight + insurance
    duty = cif * inp.tariff_pct / 100
    import_costs = inp.import_costs_jpy_total / inp.units
    landed = cif + duty + import_costs

    importer_price = _margin_price(landed, inp.importer_margin_pct, "Importer")
    wholesale_price = _margin_price(importer_price, inp.wholesale_margin_pct, "Wholesale")
    retail_ex_tax = _margin_price(wholesale_price, inp.retail_margin_pct, "Retail")
    consumption_tax = retail_ex_tax * inp.consumption_tax_pct / 100
    shelf = retail_ex_tax + consumption_tax

    lines = [
        CostLine(label="EXW price", jpy_per_unit=_r(exw),
                 note=f"{inp.exw_price_eur:.2f} € × {fx:g} JPY/€"),
        CostLine(label="Freight & export handling", jpy_per_unit=_r(freight),
                 note=f"{inp.freight_eur_total:,.0f} € ÷ {inp.units:,} units"),
        CostLine(label="Insurance", jpy_per_unit=_r(insurance),
                 note=f"{inp.insurance_pct:g}% of EXW + freight"),
        CostLine(label="CIF value (subtotal)", jpy_per_unit=_r(cif), note="Customs value basis"),
        CostLine(label="Import duty", jpy_per_unit=_r(duty),
                 note=f"{inp.tariff_pct:g}% of CIF — confirm MFN vs EU–Japan EPA rate for the HS code"),
        CostLine(label="Import costs", jpy_per_unit=_r(import_costs),
                 note=f"¥{inp.import_costs_jpy_total:,.0f} ÷ {inp.units:,} units (clearance, inspection, labels, inland)"),
        CostLine(label="Landed cost (subtotal)", jpy_per_unit=_r(landed), note="Importer's duty-paid cost"),
        CostLine(label="Importer margin", jpy_per_unit=_r(importer_price - landed),
                 note=f"{inp.importer_margin_pct:g}% of importer selling price"),
        CostLine(label="Importer selling price", jpy_per_unit=_r(importer_price)),
        CostLine(label="Wholesale margin", jpy_per_unit=_r(wholesale_price - importer_price),
                 note=f"{inp.wholesale_margin_pct:g}% of wholesale selling price"),
        CostLine(label="Wholesale price", jpy_per_unit=_r(wholesale_price)),
        CostLine(label="Retail margin", jpy_per_unit=_r(retail_ex_tax - wholesale_price),
                 note=f"{inp.retail_margin_pct:g}% of retail price before tax"),
        CostLine(label="Retail price before tax", jpy_per_unit=_r(retail_ex_tax)),
        CostLine(label="Consumption tax", jpy_per_unit=_r(consumption_tax),
                 note=f"{inp.consumption_tax_pct:g}% (food is usually at the reduced rate; alcohol at the standard rate)"),
        CostLine(label="Estimated shelf price", jpy_per_unit=_r(shelf), note="Consumer price incl. consumption tax"),
    ]
    assumptions = [
        f"Exchange rate {fx:g} JPY per EUR (user-editable).",
        f"Shipment of {inp.units:,} retail units sharing {inp.freight_eur_total:,.0f} € freight and "
        f"¥{inp.import_costs_jpy_total:,.0f} import costs.",
        "Margins are expressed on the selling price at each level (price = cost ÷ (1 − margin)).",
        f"Duty {inp.tariff_pct:g}% applied to the CIF value; the real rate depends on the HS code and EPA origin proof.",
        "Import consumption tax paid at customs is assumed creditable for the importer and is excluded from cost.",
        "Excludes liquor tax, sample costs, promotion and listing fees, and currency hedging.",
        "Estimate for a first price conversation — confirm every input with the importer.",
    ]
    return LandedCostScenario(
        product_name=product_name, input=inp, lines=lines, landed_cost_jpy=_r(landed),
        importer_price_jpy=_r(importer_price), wholesale_price_jpy=_r(wholesale_price), shelf_price_jpy=_r(shelf),
        shelf_price_multiple=round(shelf / exw, 2), assumptions=assumptions,
        exw_price_source=exw_price_source,
    )
