"""Intake Agent — builds the producer profile and fans out the per-product work.

Sources, in order of authority:
  1. ``project.company`` — data the producer typed in. It always wins.
  2. ``project.website_url`` — the producer's own site (multi-page fetch).
     * live: the model extracts the company and products; every product must be backed by text that is
       literally on the site (code check), and certifications / prices / shelf life are kept only when
       they appear on the site too. Nothing is invented.
     * mock: no network. A deterministic, clearly illustrative profile is derived from the address.
"""
from __future__ import annotations

import re
from urllib.parse import urlparse

from pydantic import BaseModel, Field

from agents.base import HOUSE_RULES
from agents.handlers._common import MAX_PRODUCTS, PRIMARY, product_keys, spec
from core.contracts import CompanyProfile, HandlerResult, ProductInput, Task, TaskSpec
from core.runtime import TaskContext
from integrations.sources import FetchedPage, SourceFetcher, verify_excerpt

SYSTEM = HOUSE_RULES + """
Role: Intake analyst. You receive the text of a food producer's own website (often Romanian or English).
Extract the company name exactly as written, a 1-2 sentence factual description, and the food products it
sells (at most 5, the most export-relevant first). For each product give: name as written on the site, a short
description, a category (one word such as honey, cheese, charcuterie, wine, spirits, jam, juice, oil,
confectionery), and ONLY the certifications, price, shelf life and packaging that are stated on the site
(otherwise null / empty). For every product copy an exact excerpt (10-200 characters, original language)
from the website that shows the product. Never add products, certifications or facts not on the site."""


class IntakeProduct(BaseModel):
    name: str
    description: str
    category: str
    certifications: list[str] = Field(default_factory=list)
    price_range_eur: str | None = None
    shelf_life: str | None = None
    packaging: str | None = None
    evidence_excerpt: str | None = None


class IntakeDraft(BaseModel):
    company_name: str
    company_description: str
    country: str = "Romania"
    products: list[IntakeProduct]


GENERIC_TITLE_WORDS = {"home", "homepage", "acasa", "acasă", "welcome", "bine ati venit", "bine ați venit",
                       "pagina principala", "pagina principală", "index", "start"}


def name_from_domain(url: str) -> str:
    host = urlparse(url if "://" in url else f"https://{url}").netloc.lower().split(":")[0]
    host = host[4:] if host.startswith("www.") else host
    label = host.split(".")[0] if host else "producer"
    return " ".join(w.capitalize() for w in re.split(r"[-_]+", label) if w) or "Producer"


def name_from_title(title: str, url: str) -> str:
    parts = [p.strip() for p in re.split(r"\s+[|\-–—:·]\s+", title or "") if p.strip()]
    parts = [p for p in parts if p.lower() not in GENERIC_TITLE_WORDS and len(p) <= 80]
    return min(parts, key=len) if parts else name_from_domain(url)


def illustrative_profile(url: str, pages: list[FetchedPage] | None = None) -> CompanyProfile:
    """Deterministic profile when no model is used. Clearly marked illustrative; never claims facts."""
    title = next((p.title for p in pages or [] if p.ok and p.title), "")
    name = name_from_title(title, url)
    return CompanyProfile(
        name=name, website=url, is_illustrative=True,
        description=(f"Profile derived from the website address {url} only — the site content was not analysed "
                     "(mock mode). Replace with the producer's own description."),
        products=[ProductInput(
            name="Illustrative product (replace with your catalogue)",
            description="Placeholder created in mock mode. Enter the real product, or run in live mode to read the site.",
            category="generic food",
        )],
    )


# Producer sites are usually Romanian or English; v1's link ranking targets Japanese company pages.
PRODUCER_LINK_HINTS = ("produse", "produs", "products", "product", "magazin", "shop", "oferta", "ofertă", "catalog",
                       "gama", "despre", "about", "company", "companie", "povestea", "story")


def rank_producer_links(links: list[tuple[str, str]], host: str) -> list[str]:
    scored: dict[str, int] = {}
    for href, text in links:
        parts = urlparse(href)
        if parts.scheme not in ("http", "https") or parts.netloc != host:
            continue
        if re.search(r"\.(pdf|jpe?g|png|gif|zip|docx?|xlsx?)$", parts.path, re.I):
            continue
        hay = f"{parts.path} {text}".lower()
        score = sum(1 for h in PRODUCER_LINK_HINTS if h in hay)
        if score:
            clean = href.split("#")[0]
            scored[clean] = max(score, scored.get(clean, 0))
    return [h for h, _ in sorted(scored.items(), key=lambda kv: -kv[1])]


def fetch_producer_site(fetcher: SourceFetcher, url: str, max_pages: int = 4,
                        max_chars_total: int = 30000) -> list[FetchedPage]:
    """Home page plus the most product/about-like same-site pages (robots.txt honoured by the fetcher)."""
    fetch_with_links = getattr(fetcher, "_fetch_with_links", None)
    if fetch_with_links is None:  # a fetcher without link access: use its own multi-page strategy
        return fetcher.fetch_site(url, max_pages=max_pages, max_chars_total=max_chars_total)
    first, links = fetch_with_links(url, max_chars_total)
    if not first.ok:
        return [first]
    pages, seen = [first], {first.url.rstrip("/")}
    budget = max_chars_total - len(first.text)
    for link in rank_producer_links(links, urlparse(first.url).netloc):
        if len(pages) >= max_pages or budget <= 1000:
            break
        if link.rstrip("/") in seen:
            continue
        seen.add(link.rstrip("/"))
        page = fetcher.fetch(link, max_chars=budget)
        if page.ok and page.text:
            pages.append(page)
            budget -= len(page.text)
    return pages


def _site_text(pages: list[FetchedPage]) -> str:
    return "\n".join(p.text for p in pages if p.ok)


def _on_site(value: str | None, text: str) -> bool:
    return bool(value) and verify_excerpt(value, text, min_len=2)


def grounded_products(draft: IntakeDraft, pages: list[FetchedPage]) -> list[ProductInput]:
    """Keep only products that the site itself shows; strip any attribute the site does not state."""
    text = _site_text(pages)
    out: list[ProductInput] = []
    seen: set[str] = set()
    for p in draft.products:
        name = p.name.strip()
        if not name or name.lower() in seen:
            continue
        if not (verify_excerpt(p.evidence_excerpt, text, min_len=10) or _on_site(name, text)):
            continue  # not visibly on the site → dropped (anti-hallucination gate)
        seen.add(name.lower())
        out.append(ProductInput(
            name=name, description=p.description.strip() or name, category=p.category.strip() or "food",
            certifications=[c for c in p.certifications if _on_site(c, text)],
            price_range_eur=p.price_range_eur if _on_site(p.price_range_eur, text) else None,
            shelf_life=p.shelf_life if _on_site(p.shelf_life, text) else None,
            packaging=p.packaging if _on_site(p.packaging, text) else None,
        ))
        if len(out) >= MAX_PRODUCTS:
            break
    return out


def merge(given: CompanyProfile | None, extracted: CompanyProfile | None, url: str | None) -> CompanyProfile:
    """Given data wins field by field; extra products found on the site are appended (deduplicated, capped)."""
    if given is None and extracted is None:
        raise RuntimeError("Nothing to analyse: provide products or a website URL.")
    if given is None:
        return extracted  # type: ignore[return-value]
    merged = given.model_copy(deep=True)
    if not merged.website and url:
        merged.website = url
    if extracted:
        names = {p.name.strip().lower() for p in merged.products}
        extra = [p for p in extracted.products if p.name.strip().lower() not in names and not extracted.is_illustrative]
        merged.products = (merged.products + extra)[:MAX_PRODUCTS]
    return merged


def fan_out(company: CompanyProfile) -> list[TaskSpec]:
    tasks: list[TaskSpec] = []
    for key in product_keys(company):
        params = {"product": key}
        tasks += [
            spec(f"product:{key}", "product", ["intake"], params),
            spec(f"regulatory:{key}", "regulatory", [f"product:{key}"], params),
            spec(f"market:{key}", "market", [f"product:{key}"], params),
            spec(f"pricing:{key}", "pricing", [f"product:{key}"], params),
            spec(f"specsheet:{key}", "specsheet", [f"product:{key}", f"regulatory:{key}"], params),
        ]
    tasks.append(spec("discovery", "discovery", [f"product:{PRIMARY}"], {"product": PRIMARY}))
    return tasks


def _extract_live(ctx: TaskContext, url: str, pages: list[FetchedPage]) -> CompanyProfile | None:
    site = "\n\n".join(f"--- PAGE {i + 1}: {p.url} ({p.title}) ---\n{p.text}" for i, p in enumerate(pages) if p.ok)
    draft = ctx.llm.generate(
        agent="intake", system=SYSTEM, user=f"WEBSITE: {url}\n\nWEBSITE TEXT:\n{site}",
        output_model=IntakeDraft, mock_factory=lambda: IntakeDraft(company_name="", company_description="", products=[]),
    )
    products = grounded_products(draft, pages)
    dropped = len(draft.products) - len(products)
    if dropped > 0:
        ctx.log(f"Dropped {dropped} product(s) the model named that are not visible on the site.", "warn")
    if not products:
        return None
    text = _site_text(pages)
    name = draft.company_name.strip()
    if not _on_site(name, text):
        name = name_from_title(next((p.title for p in pages if p.ok and p.title), ""), url)
    return CompanyProfile(name=name, country=draft.country or "Romania", website=url, products=products,
                          description=draft.company_description.strip() or f"Food producer ({url}).")


def handle(ctx: TaskContext, task: Task) -> HandlerResult:
    given, url = ctx.project.company, (ctx.project.website_url or "").strip() or None
    extracted: CompanyProfile | None = None
    if url and ctx.settings.is_mock:
        if given is None:
            extracted = illustrative_profile(url)
            ctx.log("Mock mode: the website was not read; created a clearly illustrative profile.", "warn")
    elif url:
        pages = fetch_producer_site(ctx.fetcher, url)
        ok = [p for p in pages if p.ok]
        ctx.log(f"Read {len(ok)} page(s) from {url}." if ok else f"Could not read {url}: "
                f"{(pages[0].error if pages else 'no response') or 'fetch failed'}", "info" if ok else "warn")
        if ok:
            extracted = _extract_live(ctx, url, ok)
        if extracted is None and given is None:
            raise RuntimeError(f"No products could be identified on {url}. Add the products manually and retry.")
    company = merge(given, extracted, url)
    ctx.put("producer_profile", "main", company)
    keys = product_keys(company)
    if len(company.products) > len(keys):
        ctx.log(f"Analysing the first {len(keys)} of {len(company.products)} products.", "warn")
    return HandlerResult(
        detail=f"{company.name}: {len(keys)} product(s)" + (" — illustrative" if company.is_illustrative else ""),
        new_tasks=fan_out(company),
    )
