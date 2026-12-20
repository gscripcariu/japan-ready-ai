"""The illustrative demo company. Replace with a real producer (with permission)."""
from core.schemas import CompanyProfile, ProductInput

DEMO_COMPANY = CompanyProfile(
    name="Carpathia Craft Foods (illustrative)",
    country="Romania",
    sector="Premium food",
    description=("Illustrative family producer of raw acacia honey from the Carpathian foothills, "
                 "selling in Romania and Germany and seeking a first importer in Japan."),
    website=None,
    export_objectives="Sign one Japanese importer or distributor for a 2027 gift-season test order.",
    is_illustrative=True,
    products=[ProductInput(
        name="Raw Carpathian Acacia Honey 250 g",
        description="Single-origin raw acacia honey, slow to crystallise, glass jar, batch-traceable.",
        category="honey",
        certifications=["HACCP (to confirm)"],
        price_range_eur="EXW 6–8 € per jar (to confirm)",
        shelf_life="24 months",
        min_order_quantity="1 pallet (to confirm)",
        packaging="250 g glass jar, gift box option",
    ), ProductInput(
        name="Carpathian Linden Honey 400 g",
        description="Raw linden (tei) honey with a minty, floral finish; glass jar; batch-traceable.",
        category="honey",
        certifications=["HACCP (to confirm)"],
        price_range_eur="EXW 7–9 € per jar (to confirm)",
        shelf_life="24 months",
        packaging="400 g glass jar",
    )],
)
