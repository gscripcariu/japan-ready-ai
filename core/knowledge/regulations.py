"""Curated regulatory knowledge base: exporting EU (Romanian) food to Japan.

Editorial policy
  * Orientation only. Every entry is phrased cautiously and ends up in the checklist with
    status ``needs_human_verification`` — nothing here is legal advice.
  * Only official sources. URLs point at top-level or long-standing section pages of Japanese
    government bodies (or the EU's Access2Markets portal), never at guessed deep links. The domain
    allowlist below is enforced by tests.
  * Models never add entries. In live mode the Regulatory Navigator may *select and prioritise*
    entries for a product and explain why they apply; ids it returns that are not in this module are
    discarded in code.

Maintainers: when you add an entry, keep the summary factual, avoid numbers you cannot source, and run
``pytest tests/v2 -k knowledge``.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Literal
from urllib.parse import urlparse

from core.contracts import RegulatoryChecklist, RegulatoryItem
from core.schemas import ProductInput

Priority = Literal["blocker", "important", "check"]

# ---------------------------------------------------------------------------------------------------------
# Categories
# ---------------------------------------------------------------------------------------------------------
CATEGORIES: tuple[str, ...] = ("honey", "dairy", "meat", "alcohol", "preserves", "beverages", "oils",
                               "confectionery", "generic")
CATEGORY_LABELS: dict[str, str] = {
    "honey": "Honey & bee products",
    "dairy": "Cheese & dairy",
    "meat": "Meat & charcuterie",
    "alcohol": "Wine & spirits",
    "preserves": "Preserves, jams & spreads",
    "beverages": "Juices, syrups & soft drinks",
    "oils": "Edible oils",
    "confectionery": "Confectionery & bakery",
    "generic": "Processed food (general)",
}

# Ordered: the first category whose keyword appears wins (alcohol before beverages, honey before preserves …).
_CATEGORY_KEYWORDS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("generic", ("vinegar", "oțet", "otet", "酢")),  # condiments: "cider vinegar" is not an alcoholic drink
    ("alcohol", ("wine", "vin", "spirit", "brandy", "palinca", "pălincă", "palinka", "tuica", "țuică", "țuica",
                 "liqueur", "lichior", "beer", "bere", "cider", "mead", "vodka", "gin", "whisky", "rachiu",
                 "ワイン", "酒")),
    ("honey", ("honey", "miere", "propolis", "pollen", "polen", "royal jelly", "lăptișor", "はちみつ", "蜂蜜")),
    ("dairy", ("cheese", "brânză", "branza", "cașcaval", "cascaval", "telemea", "dairy", "milk", "lapte", "yogurt",
               "yoghurt", "iaurt", "butter", "unt", "cream", "smântână", "チーズ", "乳")),
    ("meat", ("meat", "carne", "charcuterie", "sausage", "cârnați", "carnati", "salami", "salam", "ham", "jambon",
              "bacon", "slănină", "slanina", "pastrami", "pork", "beef", "lamb", "poultry", "pâté", "pate", "ハム")),
    ("beverages", ("juice", "suc", "syrup", "sirop", "soft drink", "lemonade", "nectar", "kombucha", "water",
                   "ジュース")),
    ("oils", ("oil", "ulei", "olive", "sunflower oil", "pumpkin seed oil", "オイル", "油")),
    ("confectionery", ("chocolate", "ciocolată", "confection", "candy", "sweets", "dulciuri", "biscuit", "cookie",
                       "cozonac", "cake", "pastry", "bakery", "wafer", "nougat", "halva", "菓子")),
    ("preserves", ("jam", "gem", "dulceață", "dulceata", "preserve", "marmalade", "magiun", "zacusca", "zacuscă",
                   "spread", "compote", "compot", "pickle", "murături", "chutney", "sauce", "ジャム")),
)

_ORGANIC = re.compile(r"\b(organic|bio|ecologic|eco)\b|有機|オーガニック", re.I)


_LETTERS = "a-zăâîșşțţéèêàç"


def _keyword_pattern(word: str) -> re.Pattern[str]:
    if re.search(r"[\u3040-\u30ff\u3400-\u9fff]", word):
        return re.compile(re.escape(word))  # Japanese: no word boundaries
    # Latin: whole words with an optional plural, so "gin" never matches "origin" nor "ham" "champagne".
    return re.compile(rf"(?<![{_LETTERS}]){re.escape(word)}(?:s|es)?(?![{_LETTERS}])", re.I)


_CATEGORY_PATTERNS = tuple((cat, tuple(_keyword_pattern(w) for w in words)) for cat, words in _CATEGORY_KEYWORDS)


def classify_category(category: str, name: str = "", description: str = "") -> str:
    """Map free-text product data to a knowledge-base category. The declared category is checked first."""
    for text in (category, f"{name} {description}"):
        hay = (text or "").lower()
        for cat, patterns in _CATEGORY_PATTERNS:
            if any(p.search(hay) for p in patterns):
                return cat
    return "generic"


def mentions_organic(product: ProductInput) -> bool:
    text = " ".join([product.name, product.description, *product.certifications])
    return bool(_ORGANIC.search(text))


# ---------------------------------------------------------------------------------------------------------
# Official sources
# ---------------------------------------------------------------------------------------------------------
OFFICIAL_DOMAINS: tuple[str, ...] = (
    "mhlw.go.jp",            # Ministry of Health, Labour and Welfare
    "maff.go.jp",            # Ministry of Agriculture, Forestry and Fisheries (AQS, PPS, JAS)
    "customs.go.jp",         # Japan Customs
    "caa.go.jp",             # Consumer Affairs Agency (food labelling)
    "nta.go.jp",             # National Tax Agency (liquor tax, consumption tax)
    "env.go.jp",             # Ministry of the Environment (packaging recycling)
    "jetro.go.jp",           # Japan External Trade Organization
    "trade.ec.europa.eu",    # EU Access2Markets
)

URL_MHLW_IMPORTED_FOODS = "https://www.mhlw.go.jp/english/topics/importedfoods/"
URL_MHLW = "https://www.mhlw.go.jp/english/"
URL_MAFF_AQS = "https://www.maff.go.jp/aqs/english/"
URL_MAFF_PPS = "https://www.maff.go.jp/pps/"
URL_MAFF_JAS = "https://www.maff.go.jp/j/jas/"
URL_CUSTOMS = "https://www.customs.go.jp/english/"
URL_CAA = "https://www.caa.go.jp/"
URL_NTA = "https://www.nta.go.jp/english/"
URL_ENV = "https://www.env.go.jp/en/"
URL_JETRO = "https://www.jetro.go.jp/en/"
URL_ACCESS2MARKETS = "https://trade.ec.europa.eu/access-to-markets/en/home"


def is_official_url(url: str | None) -> bool:
    if not url:
        return False
    parts = urlparse(url)
    host = parts.netloc.lower()
    return parts.scheme == "https" and any(host == d or host.endswith("." + d) for d in OFFICIAL_DOMAINS)


# ---------------------------------------------------------------------------------------------------------
# Entries
# ---------------------------------------------------------------------------------------------------------
ALL = "*"


@dataclass(frozen=True)
class KBItem:
    id: str
    topic: str
    authority: str
    summary: str
    url: str
    priority: Priority
    categories: tuple[str, ...]          # ("*",) = every category
    applies_because: str                 # template; {product} and {category} are filled in
    core: bool = True                    # always included for matching categories (even if a model omits it)
    trigger: Literal["organic"] | None = None   # only when the trigger is present
    exclude: tuple[str, ...] = ()        # categories excluded from an ALL item

    def matches(self, category: str, organic: bool) -> bool:
        if category in self.exclude:
            return False
        if self.trigger == "organic" and not organic:
            return False
        return ALL in self.categories or category in self.categories

    def to_item(self, product_name: str, category: str, applies_because: str | None = None,
                priority: Priority | None = None) -> RegulatoryItem:
        label = CATEGORY_LABELS.get(category, category)
        return RegulatoryItem(
            topic=self.topic, authority=self.authority, requirement_summary=self.summary,
            applies_because=applies_because or self.applies_because.format(product=product_name, category=label),
            official_source_url=self.url, priority=priority or self.priority,
        )


KB_ITEMS: tuple[KBItem, ...] = (
    # ------------------------------------------------------------------ every food import
    KBItem(
        id="fsa_import_notification", topic="Food Sanitation Act — import notification",
        authority="MHLW (quarantine stations)",
        summary=("Food imported for sale must be notified to an MHLW quarantine station for each consignment; "
                 "the station can order inspection before the goods are released. The importer files the "
                 "notification and usually asks the producer for an ingredient and manufacturing-process sheet."),
        url=URL_MHLW_IMPORTED_FOODS, priority="blocker", categories=(ALL,),
        applies_because="{product} would be imported into Japan for sale as food."),
    KBItem(
        id="food_labeling_standards", topic="Japanese labelling — Food Labeling Act / Food Labeling Standards",
        authority="Consumer Affairs Agency",
        summary=("Prepackaged food sold in Japan needs a Japanese label: product name, ingredients and additives, "
                 "net quantity, best-before or use-by date, storage method, country of origin and the name and "
                 "address of the importer in Japan; most processed foods also need nutrition facts. The importer "
                 "normally applies the label, using data supplied by the producer."),
        url=URL_CAA, priority="blocker", categories=(ALL,),
        applies_because="{product} would be sold to consumers in Japan as prepackaged food."),
    KBItem(
        id="allergen_labelling", topic="Allergen labelling (specified raw materials)",
        authority="Consumer Affairs Agency",
        summary=("Specified allergenic raw materials (for example wheat, buckwheat, egg, milk, peanut, shrimp, "
                 "crab and walnut) must be declared, and further items are recommended. Japanese conventions for "
                 "declaring allergens differ from EU rules; provide a full allergen and cross-contact statement."),
        url=URL_CAA, priority="important", categories=(ALL,),
        applies_because="Japanese allergen rules apply to all prepackaged food, including {product}."),
    KBItem(
        id="additives_and_residues", topic="Food additives, specifications and residue limits (positive list)",
        authority="MHLW",
        summary=("Only additives permitted in Japan may be used, and Japan sets its own maximum residue limits for "
                 "agricultural chemicals under a positive-list system. A product that complies with EU rules can "
                 "still fail Japanese limits; a recent certificate of analysis helps the importer."),
        url=URL_MHLW, priority="important", categories=(ALL,),
        applies_because="Ingredients and any additives in {product} are checked against Japanese standards."),
    KBItem(
        id="tariff_and_epa_origin", topic="Tariff classification and EU–Japan EPA preferential treatment",
        authority="Japan Customs",
        summary=("The duty rate depends on the HS classification. EU-origin goods can qualify for preferential "
                 "rates under the EU–Japan Economic Partnership Agreement when origin is documented (for example a "
                 "statement on origin by the exporter); otherwise the general rate applies. Confirm the rate for "
                 "the exact HS code before quoting prices."),
        url=URL_CUSTOMS, priority="important", categories=(ALL,),
        applies_because="Import duty on {product} depends on its HS code and EPA origin documentation."),
    KBItem(
        id="epa_exporter_guidance", topic="EU exporter guidance for Japan (Access2Markets)",
        authority="European Commission (Access2Markets)",
        summary=("The EU's Access2Markets portal lists product-specific tariffs, rules of origin and procedures for "
                 "exporting from the EU to Japan, including how to make the EPA statement on origin."),
        url=URL_ACCESS2MARKETS, priority="check", categories=(ALL,),
        applies_because="{product} would be exported from the EU (Romania) to Japan."),
    KBItem(
        id="consumption_tax_food", topic="Consumption tax — reduced rate for food",
        authority="National Tax Agency",
        summary=("Food and non-alcoholic beverages are generally subject to the reduced 8% consumption-tax rate, "
                 "while alcoholic beverages and restaurant service are at the standard 10% rate. Import consumption "
                 "tax is collected at customs and is normally creditable for the importer."),
        url=URL_NTA, priority="check", categories=(ALL,), exclude=("alcohol",),
        applies_because="Retail pricing of {product} must include Japanese consumption tax."),
    KBItem(
        id="packaging_recycling", topic="Containers and Packaging Recycling Act",
        authority="Ministry of the Environment / METI",
        summary=("Businesses that import and sell goods in containers or packaging (glass, PET, paper, plastic) in "
                 "Japan may have recycling obligations. This is normally the importer's responsibility; share the "
                 "packaging materials and weights."),
        url=URL_ENV, priority="check", categories=(ALL,),
        applies_because="{product} is sold in retail packaging."),
    KBItem(
        id="jetro_import_guides", topic="Product-specific import guidance (JETRO)",
        authority="JETRO",
        summary=("JETRO publishes overviews of Japanese import regulations and procedures by product group. Use them "
                 "as a starting point, then confirm details with the importer or a customs broker."),
        url=URL_JETRO, priority="check", categories=(ALL,),
        applies_because="General orientation for importing {category} into Japan."),

    # ------------------------------------------------------------------ honey
    KBItem(
        id="honey_residues", topic="Veterinary-drug and agrochemical residues in honey",
        authority="MHLW (quarantine stations)",
        summary=("Imported honey is subject to residue monitoring for veterinary drugs (such as antibiotics used in "
                 "beekeeping) and agricultural chemicals under Japanese limits. Recent residue analyses from an "
                 "accredited laboratory make the importer's checks easier."),
        url=URL_MHLW_IMPORTED_FOODS, priority="important", categories=("honey",),
        applies_because="{product} is a bee product; residue checks are common for imported honey."),
    KBItem(
        id="honey_labelling_code", topic="Honey labelling rules (fair competition code)",
        authority="Consumer Affairs Agency",
        summary=("An industry fair-competition code under Japan's misleading-representation rules governs how honey "
                 "products are named and described (for example pure versus blended honey and origin statements). "
                 "Claims such as 'raw' need wording the importer can support."),
        url=URL_CAA, priority="important", categories=("honey",),
        applies_because="{product} would be labelled and sold as honey (はちみつ) in Japan."),
    KBItem(
        id="honey_infant_advisory", topic="Infant-botulism advisory on honey",
        authority="MHLW",
        summary=("MHLW advises that honey should not be given to infants under one year old, and Japanese honey "
                 "labels commonly carry this caution. Confirm the exact label wording with the importer."),
        url=URL_MHLW, priority="check", categories=("honey",),
        applies_because="{product} is honey."),

    # ------------------------------------------------------------------ dairy
    KBItem(
        id="dairy_animal_quarantine", topic="Animal quarantine for dairy products",
        authority="MAFF Animal Quarantine Service",
        summary=("Dairy products can be subject to animal-quarantine inspection and may require an export health "
                 "certificate issued by the exporting country's veterinary authority. Eligibility depends on the "
                 "product type and the animal-health status of the country of origin."),
        url=URL_MAFF_AQS, priority="blocker", categories=("dairy",),
        applies_because="{product} is an animal-origin (dairy) product."),
    KBItem(
        id="dairy_milk_ordinance", topic="Compositional and microbiological standards for milk products",
        authority="MHLW",
        summary=("Milk and milk products must meet Japanese compositional and microbiological standards set by "
                 "ministerial ordinance; product types (for example natural versus processed cheese) have their own "
                 "definitions and labelling categories."),
        url=URL_MHLW, priority="important", categories=("dairy",),
        applies_because="{product} is a milk product."),
    KBItem(
        id="dairy_tariff_quota", topic="Dairy tariffs and tariff-rate quotas",
        authority="Japan Customs",
        summary=("Many dairy products face significant tariffs or tariff-rate quotas. The EU–Japan EPA reduces some "
                 "cheese tariffs, in some cases within quotas. Confirm the applicable rate and quota availability "
                 "for the exact HS code."),
        url=URL_CUSTOMS, priority="important", categories=("dairy",),
        applies_because="Dairy duty treatment strongly affects the landed cost of {product}."),

    # ------------------------------------------------------------------ meat
    KBItem(
        id="meat_animal_quarantine", topic="Animal quarantine and country eligibility for meat products",
        authority="MAFF Animal Quarantine Service",
        summary=("Meat and meat products, including cured and processed products such as sausages and salami, need "
                 "an export health certificate and an eligible country and establishment. Japan suspends imports "
                 "from countries or zones affected by animal diseases such as African swine fever or avian "
                 "influenza — check the current eligibility of Romania for this product before any commercial step."),
        url=URL_MAFF_AQS, priority="blocker", categories=("meat",),
        applies_because="{product} is a meat product; eligibility of the origin country is decisive."),
    KBItem(
        id="meat_product_standards", topic="Manufacturing standards for meat products",
        authority="MHLW",
        summary=("Meat products must meet Japanese manufacturing standards and specifications (for example limits on "
                 "nitrite and requirements by product type) that can differ from EU practice."),
        url=URL_MHLW, priority="important", categories=("meat",),
        applies_because="{product} is a processed meat product."),

    # ------------------------------------------------------------------ alcohol
    KBItem(
        id="liquor_tax_licence", topic="Liquor Tax Act — licensing and liquor tax",
        authority="National Tax Agency",
        summary=("Selling imported alcohol requires the importer or distributor to hold the appropriate liquor "
                 "licence. Liquor tax is levied on import according to category and alcohol content, and labels "
                 "need specific Japanese items (for example alcohol content and category)."),
        url=URL_NTA, priority="blocker", categories=("alcohol",),
        applies_because="{product} is an alcoholic beverage."),
    KBItem(
        id="consumption_tax_alcohol", topic="Consumption tax — standard rate for alcohol",
        authority="National Tax Agency",
        summary=("Alcoholic beverages are excluded from the reduced consumption-tax rate and are taxed at the "
                 "standard 10% rate. Import consumption tax is normally creditable for the importer."),
        url=URL_NTA, priority="check", categories=("alcohol",),
        applies_because="Retail pricing of {product} must include the standard consumption-tax rate."),
    KBItem(
        id="alcohol_epa", topic="EU–Japan EPA treatment of wine and spirits",
        authority="Japan Customs",
        summary=("Many EU wines and spirits benefit from preferential tariff treatment under the EU–Japan EPA when "
                 "origin is documented, and listed geographical indications are protected. Confirm the rate for "
                 "the exact HS code."),
        url=URL_CUSTOMS, priority="important", categories=("alcohol",),
        applies_because="Duty treatment of {product} depends on EPA origin documentation."),

    # ------------------------------------------------------------------ preserves
    KBItem(
        id="preserves_quality_labelling", topic="Quality labelling categories for jams and similar products",
        authority="Consumer Affairs Agency",
        summary=("Jams, marmalades and similar products have quality-labelling rules that tie product names to "
                 "composition (for example soluble-solids content). Confirm which Japanese product name category "
                 "applies."),
        url=URL_CAA, priority="check", categories=("preserves",),
        applies_because="{product} is a preserve or spread whose Japanese name depends on composition."),

    # ------------------------------------------------------------------ beverages
    KBItem(
        id="soft_drink_standards", topic="Standards for non-alcoholic beverages (清涼飲料水)",
        authority="MHLW",
        summary=("Non-alcoholic beverages, including juices and syrups, must meet Japanese composition and "
                 "manufacturing standards (for example sterilisation requirements). Importers usually request a "
                 "description of the manufacturing process."),
        url=URL_MHLW, priority="important", categories=("beverages",),
        applies_because="{product} is a non-alcoholic beverage or beverage base."),
    KBItem(
        id="juice_labelling", topic="Juice-content naming and labelling",
        authority="Consumer Affairs Agency",
        summary=("Fruit-juice content and naming (for example 果汁100%) follow specific labelling rules; drinks below "
                 "certain juice percentages cannot use some names or images."),
        url=URL_CAA, priority="important", categories=("beverages",),
        applies_because="The Japanese name and front-of-pack claims for {product} depend on juice content."),

    # ------------------------------------------------------------------ oils
    KBItem(
        id="oil_quality_labelling", topic="Quality labelling for edible oils",
        authority="Consumer Affairs Agency",
        summary=("Edible oils follow quality-labelling rules on product names (for example オリーブ油, ひまわり油) and "
                 "blends; voluntary JAS grades also exist."),
        url=URL_CAA, priority="important", categories=("oils",),
        applies_because="{product} is an edible oil."),
    KBItem(
        id="oil_analysis", topic="Specifications and analysis for edible fats and oils",
        authority="MHLW",
        summary=("Edible fats and oils may be checked against Japanese standards and additive rules; a recent "
                 "certificate of analysis supports the import notification."),
        url=URL_MHLW, priority="check", categories=("oils",),
        applies_because="{product} is an edible oil."),

    # ------------------------------------------------------------------ confectionery
    KBItem(
        id="confectionery_additives", topic="Colours, sweeteners and additives in confectionery",
        authority="MHLW",
        summary=("Colours, sweeteners, glazing agents and other additives common in EU confectionery must be "
                 "permitted in Japan; some are not permitted or are restricted. Check the full recipe."),
        url=URL_MHLW, priority="important", categories=("confectionery",),
        applies_because="{product} is confectionery or bakery, where additive differences are common."),

    # ------------------------------------------------------------------ plant material
    KBItem(
        id="plant_quarantine_check", topic="Plant quarantine check for plant-based ingredients",
        authority="MAFF Plant Protection Station",
        summary=("Fully processed products are generally outside plant quarantine, but products containing fresh or "
                 "dried plant material (nuts, seeds, dried fruit, herbs) should be checked against plant-quarantine "
                 "requirements."),
        url=URL_MAFF_PPS, priority="check", categories=("preserves", "oils", "confectionery", "generic"),
        applies_because="{product} may contain plant-based ingredients."),

    # ------------------------------------------------------------------ organic claims
    KBItem(
        id="organic_jas", topic="Organic JAS for organic claims",
        authority="MAFF (Organic JAS)",
        summary=("Products sold as organic (有機 / オーガニック) in Japan must carry the Organic JAS mark. Japan recognises "
                 "certain foreign organic systems, including the EU's for defined product scopes, as equivalent, "
                 "which allows a JAS-certified importer to label the product — confirm the scope for this product."),
        url=URL_MAFF_JAS, priority="blocker", categories=(ALL,), trigger="organic",
        applies_because="{product} is described or certified as organic."),
)

_BY_ID = {i.id: i for i in KB_ITEMS}
assert len(_BY_ID) == len(KB_ITEMS), "duplicate knowledge-base ids"

PRIORITY_ORDER: dict[str, int] = {"blocker": 0, "important": 1, "check": 2}


def get_item(item_id: str) -> KBItem | None:
    return _BY_ID.get(item_id)


def all_urls() -> set[str]:
    return {i.url for i in KB_ITEMS}


def candidate_items(category: str, organic: bool = False) -> list[KBItem]:
    """Every KB entry relevant to a category, most important first (stable order within a priority)."""
    items = [i for i in KB_ITEMS if i.matches(category, organic)]
    return sorted(items, key=lambda i: PRIORITY_ORDER[i.priority])


def build_checklist(product: ProductInput, category: str | None = None,
                    selected: list[tuple[str, str | None, Priority | None]] | None = None) -> RegulatoryChecklist:
    """Deterministic checklist for a product.

    ``selected`` (optional, from a model) is a list of ``(kb_id, applies_because, priority)``. Unknown ids are
    ignored; core items for the category are always kept, so a model can re-word and re-prioritise but never
    silently drop a blocker or add a rule.
    """
    cat = category or classify_category(product.category, product.name, product.description)
    candidates = candidate_items(cat, mentions_organic(product))
    allowed = {i.id: i for i in candidates}
    chosen: dict[str, tuple[str | None, Priority | None]] = {}
    for kb_id, because, prio in selected or []:
        if kb_id in allowed and kb_id not in chosen:
            chosen[kb_id] = ((because or "").strip() or None, prio if prio in PRIORITY_ORDER else None)
    for item in candidates:
        if item.core and item.id not in chosen:
            chosen[item.id] = (None, None)
    items = []
    for item in candidates:  # keep KB order for stability
        if item.id in chosen:
            because, prio = chosen[item.id]
            # A model may raise a priority but never downgrade a KB blocker.
            if item.priority == "blocker":
                prio = "blocker"
            items.append(item.to_item(product.name, cat, because, prio))
    items.sort(key=lambda it: PRIORITY_ORDER[it.priority])
    return RegulatoryChecklist(product_name=product.name, category=CATEGORY_LABELS[cat], items=items)
