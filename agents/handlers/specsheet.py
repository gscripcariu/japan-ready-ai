"""Spec-Sheet Writer — 商品規格書 draft.

Every value comes from the producer's own data (status ``provided``); anything not provided is ``要確認``
(``to_confirm``). The only model output is the Japanese product name in live mode, which is checked to
contain Japanese script; mock mode uses a safe, katakana-free fallback.
"""
from __future__ import annotations

import re

from pydantic import BaseModel

from agents.base import HOUSE_RULES
from agents.handlers._common import company_of, product_key, product_of
from core.contracts import CompanyProfile, HandlerResult, ProductInput, RegulatoryChecklist, SpecField, SpecSheet, Task
from core.japanese_checks import JA_CHAR
from core.runtime import TaskContext

TO_CONFIRM = "要確認"
COUNTRY_JA = {"romania": "ルーマニア", "moldova": "モルドバ", "bulgaria": "ブルガリア", "hungary": "ハンガリー"}
_QUANTITY = re.compile(r"(\d+(?:[.,]\d+)?)\s?(kg|g|ml|cl|l)\b", re.I)

SYSTEM = HOUSE_RULES + """
Role: Japanese product-naming specialist. Give the Japanese trade name for one imported food product as a
Japanese importer would write it on a 商品規格書 (e.g. ルーマニア産 アカシアはちみつ 250g). Use only facts in the
product data; do not add claims (organic, raw, premium) that are not in the data. Return only the name."""


class SpecNameDraft(BaseModel):
    product_name_ja: str


def fallback_name_ja(product: ProductInput, company: CompanyProfile) -> str:
    country = COUNTRY_JA.get(company.country.strip().lower(), company.country)
    return f"{country}産 {product.name}"


def _quantity(product: ProductInput) -> str | None:
    m = _QUANTITY.search(f"{product.name} {product.packaging or ''}")
    return f"{m.group(1)} {m.group(2)}" if m else None


def _field(label_ja: str, label_en: str, value: str | None) -> SpecField:
    value = (value or "").strip()
    return SpecField(label_ja=label_ja, label_en=label_en, value=value or TO_CONFIRM,
                     status="provided" if value else "to_confirm")


def build_fields(product: ProductInput, company: CompanyProfile, name_ja: str) -> list[SpecField]:
    country = COUNTRY_JA.get(company.country.strip().lower())
    origin = f"{country}（{company.country}）" if country else company.country
    return [
        _field("商品名", "Product name", f"{name_ja} / {product.name}"),
        _field("原材料名", "Ingredients", None),
        _field("内容量", "Net quantity", _quantity(product)),
        _field("賞味期限", "Shelf life (best before)", product.shelf_life),
        _field("保存方法", "Storage method", None),
        _field("原産国名", "Country of origin", origin),
        _field("製造者", "Manufacturer", f"{company.name}（{company.country}）"),
        _field("輸入者", "Importer (name and address in Japan)", None),
        _field("アレルゲン（特定原材料等）", "Allergens", None),
        _field("栄養成分表示", "Nutrition facts (per 100 g)", None),
        _field("荷姿", "Packaging", product.packaging),
        _field("ケース入数", "Units per case", None),
        _field("JANコード", "JAN / EAN barcode", None),
        _field("HSコード", "HS code", None),
        _field("認証", "Certifications", ", ".join(product.certifications)),
        _field("最低発注数量", "Minimum order quantity", product.min_order_quantity),
        _field("価格条件", "Price terms",
               product.price_range_eur
               or (f"EXW {product.exw_price_eur:.2f} € per unit" if product.exw_price_eur is not None else None)),
    ]


def _name_ja(ctx: TaskContext, product: ProductInput, company: CompanyProfile) -> tuple[str, bool]:
    fallback = fallback_name_ja(product, company)
    if ctx.settings.is_mock:
        return fallback, False
    draft = ctx.llm.generate(
        agent="specsheet", system=SYSTEM,
        user=f"PRODUCT: {product.model_dump_json()}\nCOUNTRY OF ORIGIN: {company.country}",
        output_model=SpecNameDraft, mock_factory=lambda: SpecNameDraft(product_name_ja=fallback),
    )
    name = re.sub(r"\s+", " ", draft.product_name_ja).strip()[:80]
    if not name or not JA_CHAR.search(name):
        ctx.log("Model name was not Japanese — using the safe fallback name.", "warn")
        return fallback, False
    return name, True


def handle(ctx: TaskContext, task: Task) -> HandlerResult:
    key = product_key(task.params, task.key)
    company = company_of(ctx)
    product = product_of(company, key)
    name_ja, translated = _name_ja(ctx, product, company)
    fields = build_fields(product, company, name_ja)
    notes = [
        f"「{TO_CONFIRM}」 fields must be completed from the producer's own documentation before sharing.",
        "Values marked provided come from the producer's profile, not from verification; check them too.",
        ("Japanese product name drafted by AI — have a native speaker review it."
         if translated else "Japanese product name is a placeholder — ask the importer for the trade name."),
    ]
    reg = ctx.artifact("regulatory", key, RegulatoryChecklist)
    if reg:
        blockers = [i.topic for i in reg.items if i.priority == "blocker"]
        if blockers:
            notes.append("Importers will ask for documents covering: " + "; ".join(blockers) + ".")
    sheet = SpecSheet(product_name_ja=name_ja, product_name_en=product.name, fields=fields, notes=notes)
    ctx.put("specsheet", key, sheet)
    open_n = sum(1 for f in fields if f.status == "to_confirm")
    ctx.log(f"{product.name}: 商品規格書 with {len(fields) - open_n} provided / {open_n} {TO_CONFIRM} field(s).")
    return HandlerResult(detail=f"{len(fields) - open_n} fields provided, {open_n} to confirm")
