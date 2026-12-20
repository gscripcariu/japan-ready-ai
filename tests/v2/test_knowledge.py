"""core/knowledge — curated regulatory knowledge base."""
import pytest

from core.contracts import ProductInput, RegulatoryChecklist
from core.knowledge import (
    CATEGORIES,
    CATEGORY_LABELS,
    KB_ITEMS,
    all_urls,
    build_checklist,
    candidate_items,
    classify_category,
    is_official_url,
)
from core.knowledge.regulations import get_item

ALL_FOOD_CORE = {"fsa_import_notification", "food_labeling_standards", "allergen_labelling",
                 "additives_and_residues", "tariff_and_epa_origin"}
CATEGORY_CORE = {
    "honey": {"honey_residues", "honey_labelling_code"},
    "dairy": {"dairy_animal_quarantine", "dairy_milk_ordinance"},
    "meat": {"meat_animal_quarantine", "meat_product_standards"},
    "alcohol": {"liquor_tax_licence", "consumption_tax_alcohol"},
    "preserves": {"preserves_quality_labelling"},
    "beverages": {"soft_drink_standards", "juice_labelling"},
    "oils": {"oil_quality_labelling"},
    "confectionery": {"confectionery_additives"},
    "generic": set(),
}


def test_every_url_is_https_and_on_an_official_domain():
    for item in KB_ITEMS:
        assert item.url.startswith("https://"), item.id
        assert is_official_url(item.url), item.id
    assert not is_official_url("https://www.mhlw.go.jp.evil.example/")
    assert not is_official_url("http://www.mhlw.go.jp/")
    assert not is_official_url(None)


def test_entries_are_complete_and_cautious():
    for item in KB_ITEMS:
        assert item.topic and item.authority and len(item.summary) > 60, item.id
        assert item.priority in {"blocker", "important", "check"}
        assert "{product}" in item.applies_because or "{category}" in item.applies_because, item.id
        assert "guarantee" not in item.summary.lower()


@pytest.mark.parametrize("category", CATEGORIES)
def test_every_category_has_its_core_items(category):
    ids = {i.id for i in candidate_items(category)}
    assert ALL_FOOD_CORE <= ids
    assert CATEGORY_CORE[category] <= ids
    assert category in CATEGORY_LABELS


@pytest.mark.parametrize("category", CATEGORIES)
def test_checklists_validate_and_carry_kb_urls_only(category):
    product = ProductInput(name=f"Test {category}", description="test", category=category)
    cl = build_checklist(product, category)
    RegulatoryChecklist.model_validate(cl.model_dump())
    assert cl.items and all(i.status == "needs_human_verification" for i in cl.items)
    assert {i.official_source_url for i in cl.items} <= all_urls()
    assert cl.items[0].priority == "blocker"
    priorities = [i.priority for i in cl.items]
    assert priorities == sorted(priorities, key=["blocker", "important", "check"].index)


def test_alcohol_uses_standard_consumption_tax_not_the_food_rate():
    ids = {i.id for i in candidate_items("alcohol")}
    assert "consumption_tax_alcohol" in ids and "consumption_tax_food" not in ids


@pytest.mark.parametrize(("category", "name", "expected"), [
    ("honey", "", "honey"),
    ("Premium food", "Telemea cheese 400 g", "dairy"),
    ("", "Fetească Neagră red wine", "alcohol"),
    ("spirits", "Pălincă de prune", "alcohol"),
    ("", "Original recipe plum jam", "preserves"),        # 'gin' must not match 'original'
    ("", "Apple cider vinegar", "generic"),               # condiment, not alcohol
    ("charcuterie", "", "meat"),
    ("", "Cold-pressed sunflower oil", "oils"),
    ("", "Sea buckthorn juice", "beverages"),
    ("", "Dark chocolate bar", "confectionery"),
    ("", "Mystery product", "generic"),
])
def test_classify_category(category, name, expected):
    assert classify_category(category, name) == expected


def test_organic_claims_add_organic_jas():
    plain = build_checklist(ProductInput(name="Honey", description="raw", category="honey"))
    organic = build_checklist(ProductInput(name="Honey", description="raw", category="honey",
                                           certifications=["EU Organic"]))
    assert "Organic JAS for organic claims" not in {i.topic for i in plain.items}
    assert "Organic JAS for organic claims" in {i.topic for i in organic.items}
    biology = build_checklist(ProductInput(name="Biological sample honey", description="x", category="honey"))
    assert "Organic JAS for organic claims" not in {i.topic for i in biology.items}


def test_model_selection_cannot_add_rules_or_drop_blockers():
    product = ProductInput(name="Salam de Sibiu", description="dry sausage", category="charcuterie")
    cl = build_checklist(product, selected=[
        ("made_up_rule", "Invented", "blocker"),
        ("meat_animal_quarantine", "Pork product from Romania.", "check"),   # attempt to downgrade a blocker
        ("jetro_import_guides", "Useful overview.", "important"),            # raising is allowed
    ])
    topics = {i.topic: i for i in cl.items}
    assert "Invented" not in {i.applies_because for i in cl.items}
    mq = topics[get_item("meat_animal_quarantine").topic]
    assert mq.priority == "blocker" and mq.applies_because == "Pork product from Romania."
    assert topics[get_item("jetro_import_guides").topic].priority == "important"
    assert get_item("fsa_import_notification").topic in topics  # core kept although the model omitted it
    assert {i.official_source_url for i in cl.items} <= all_urls()
