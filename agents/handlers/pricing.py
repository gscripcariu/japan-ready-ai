"""Pricing Strategist — deterministic landed-cost scenario per product (core/pricing.py).

Inputs come from the product's stated price range and the project's exchange rate. When no EUR price can be
read, a clearly labelled placeholder is used and the assumption says so; QA and next actions flag it.
"""
from __future__ import annotations

import re

from agents.handlers._common import company_of, product_key, product_of
from core.contracts import HandlerResult, LandedCostInput, Task
from core.knowledge import classify_category
from core.pricing import calculate
from core.runtime import TaskContext

PLACEHOLDER_EXW_EUR = 6.0
PLACEHOLDER_NOTE = "PLACEHOLDER EXW price"   # QA and next actions look for this marker
TARIFF_NOTE = "Duty set to 0% as a placeholder"
_NUMBER = re.compile(r"\d+(?:[.,]\d+)?")
_OTHER_CURRENCY = re.compile(r"\b(?:ron|lei|leu|usd|gbp|jpy)\b|[$£¥]|円", re.I)
_EUR = re.compile(r"€|\beur\b|\beuro", re.I)


def parse_exw_eur(price_range: str | None) -> float | None:
    """Midpoint of the EUR figures in a free-text price range, e.g. 'EXW 6–8 € per jar' → 7.0.

    Returns None when the text has no number, names another currency, or never mentions EUR.
    """
    if not price_range or _OTHER_CURRENCY.search(price_range) or not _EUR.search(price_range):
        return None
    nums = [float(n.replace(",", ".")) for n in _NUMBER.findall(price_range)]
    nums = [n for n in nums if 0 < n < 10_000][:2]
    if not nums:
        return None
    return round(sum(nums) / len(nums), 2)


def handle(ctx: TaskContext, task: Task) -> HandlerResult:
    key = product_key(task.params, task.key)
    product = product_of(company_of(ctx), key)
    entered = product.exw_price_eur
    exw = entered if entered is not None else parse_exw_eur(product.price_range_eur)
    is_alcohol = classify_category(product.category, product.name, product.description) == "alcohol"
    inp = LandedCostInput(exw_price_eur=exw or PLACEHOLDER_EXW_EUR, fx_eur_jpy=ctx.project.settings.fx_eur_jpy,
                          consumption_tax_pct=10.0 if is_alcohol else 8.0)
    scenario = calculate(inp, product.name, exw_price_source="producer" if entered is not None else "default")
    if exw is None:
        scenario.assumptions.insert(0, f"{PLACEHOLDER_NOTE}: {PLACEHOLDER_EXW_EUR:.2f} € — no EUR price could be "
                                       f"read from '{product.price_range_eur or 'not provided'}'. Enter the real "
                                       "EXW price in the calculator.")
    elif entered is not None:
        scenario.assumptions.insert(0, f"EXW {exw:.2f} € = price from producer (entered for this product).")
    else:
        scenario.assumptions.insert(0, f"EXW {exw:.2f} € = midpoint of the stated price range "
                                       f"'{product.price_range_eur}'.")
    scenario.assumptions.insert(1, f"{TARIFF_NOTE} — look up the applied rate (MFN vs EU–Japan EPA) for the HS code.")
    if is_alcohol:
        scenario.assumptions.append("Alcohol: standard 10% consumption tax; liquor tax is NOT included and must be added.")
    ctx.put("pricing", key, scenario)
    ctx.log(f"{product.name}: landed ¥{scenario.landed_cost_jpy:,.0f}, shelf ≈ ¥{scenario.shelf_price_jpy:,.0f} "
            f"(×{scenario.shelf_price_multiple} EXW)" + (" — placeholder EXW" if exw is None else ""),
            "warn" if exw is None else "info")
    return HandlerResult(detail=f"Shelf ≈ ¥{scenario.shelf_price_jpy:,.0f} (×{scenario.shelf_price_multiple} EXW)"
                                + (" — placeholder EXW" if exw is None else ""))
