"""core/pricing.py — transparent landed-cost arithmetic, and the Pricing Strategist's input derivation."""
import pytest

from agents.handlers import pricing as pricing_handler
from agents.handlers.pricing import PLACEHOLDER_NOTE, parse_exw_eur
from core.config import Settings
from core.contracts import (
    CompanyProfile,
    Job,
    LandedCostInput,
    LandedCostScenario,
    ProductInput,
    Project,
    Task,
)
from core.pricing import calculate
from tests.v2.fakes import FakeStore, make_ctx


def _inp(**kw) -> LandedCostInput:
    base = dict(exw_price_eur=10.0, fx_eur_jpy=160.0, units=1000, freight_eur_total=1000.0, insurance_pct=0.0,
                tariff_pct=10.0, import_costs_jpy_total=100_000.0, importer_margin_pct=20.0,
                wholesale_margin_pct=10.0, retail_margin_pct=30.0, consumption_tax_pct=8.0)
    base.update(kw)
    return LandedCostInput(**base)


def test_hand_computed_example():
    s = calculate(_inp(), "Test honey")
    # EXW 1600 + freight 160 = CIF 1760; duty 176; import 100 → landed 2036
    assert s.landed_cost_jpy == pytest.approx(2036.0)
    assert s.importer_price_jpy == pytest.approx(2545.0)            # 2036 / 0.8
    assert s.wholesale_price_jpy == pytest.approx(2827.78, abs=0.01)  # 2545 / 0.9
    retail = 2545 / 0.9 / 0.7
    assert s.shelf_price_jpy == pytest.approx(retail * 1.08, abs=0.01)
    assert s.shelf_price_multiple == pytest.approx(round(retail * 1.08 / 1600, 2))
    assert s.is_estimate is True and s.product_name == "Test honey"


def test_lines_are_consistent():
    s = calculate(_inp(insurance_pct=0.5), "X")
    by = {ln.label: ln.jpy_per_unit for ln in s.lines}
    components = by["EXW price"] + by["Freight & export handling"] + by["Insurance"]
    assert by["CIF value (subtotal)"] == pytest.approx(components, abs=0.02)
    assert by["Landed cost (subtotal)"] == pytest.approx(
        by["CIF value (subtotal)"] + by["Import duty"] + by["Import costs"], abs=0.02)
    assert by["Estimated shelf price"] == s.shelf_price_jpy
    assert by["Insurance"] == pytest.approx((1600 + 160) * 0.005, abs=0.01)
    assert all(ln.note or "price" in ln.label.lower() for ln in s.lines)


def test_zero_margins_and_tax_reduce_to_landed_cost():
    s = calculate(_inp(importer_margin_pct=0, wholesale_margin_pct=0, retail_margin_pct=0, consumption_tax_pct=0), "X")
    assert s.shelf_price_jpy == pytest.approx(s.landed_cost_jpy)


def test_margin_of_95_percent_or_more_is_rejected():
    with pytest.raises(ValueError, match="margin"):
        calculate(_inp(retail_margin_pct=100), "X")


def test_assumptions_are_explicit_and_scenario_round_trips():
    s = calculate(_inp(), "X")
    text = " ".join(s.assumptions)
    assert "160" in text and "selling price" in text and "HS code" in text
    assert LandedCostScenario.model_validate(s.model_dump(mode="json")) == s


@pytest.mark.parametrize(("text", "expected"), [
    ("EXW 6–8 € per jar (to confirm)", 7.0),
    ("€4,50 per unit", 4.5),
    ("7 EUR", 7.0),
    ("between 3.20 and 4.80 euro", 4.0),
    ("25 RON per jar", None),
    ("on request", None),
    ("12", None),          # no currency: never assume EUR
    (None, None),
])
def test_parse_exw_eur(text, expected):
    assert parse_exw_eur(text) == expected


def test_placeholder_marker_is_stable():
    assert PLACEHOLDER_NOTE == "PLACEHOLDER EXW price"


def test_calculate_defaults_price_source_to_default():
    assert calculate(_inp(), "X").exw_price_source == "default"
    assert calculate(_inp(), "X", exw_price_source="producer").exw_price_source == "producer"


def _run_pricing(product: ProductInput) -> LandedCostScenario:
    settings = Settings(jra_mode="mock", search_provider="none")
    project = Project(company=CompanyProfile(name="Producer", description="Test", products=[product]))
    store, job = FakeStore(), Job(project_id=project.id, mode="mock")
    ctx = make_ctx(store, settings, project, job, agent="Pricing Strategist", task_key="pricing:p1")
    task = Task(job_id=job.id, key="pricing:p1", kind="pricing", params={"product": "p1"})
    pricing_handler.handle(ctx, task)
    return LandedCostScenario.model_validate(store.get_artifact(job.id, "pricing", "p1").data)


def test_pricing_agent_prefers_entered_exw_price_over_price_range():
    s = _run_pricing(ProductInput(name="Honey", description="Raw honey", category="honey",
                                  price_range_eur="EXW 6–8 € per jar", exw_price_eur=4.5))
    assert s.input.exw_price_eur == 4.5
    assert s.exw_price_source == "producer"
    assert s.assumptions[0].startswith("EXW 4.50 € = price from producer")
    assert not any(PLACEHOLDER_NOTE in a for a in s.assumptions)


def test_pricing_agent_falls_back_to_price_range_then_placeholder():
    ranged = _run_pricing(ProductInput(name="Honey", description="Raw honey", category="honey",
                                       price_range_eur="EXW 6–8 € per jar"))
    assert ranged.input.exw_price_eur == 7.0 and ranged.exw_price_source == "default"
    missing = _run_pricing(ProductInput(name="Honey", description="Raw honey", category="honey"))
    assert missing.exw_price_source == "default"
    assert any(PLACEHOLDER_NOTE in a for a in missing.assumptions)


def test_product_input_rejects_non_positive_exw_price():
    with pytest.raises(ValueError):
        ProductInput(name="Honey", description="Raw honey", category="honey", exw_price_eur=0)
