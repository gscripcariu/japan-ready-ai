"""Fetch public web pages and check claims against them.

`verify_excerpt` is what turns an AI statement into a VERIFIED fact: the
supporting excerpt the model quoted must really appear in the page we fetched.
If it does not, the claim is downgraded. This is deliberately simple and strict.
"""
from __future__ import annotations

import logging
import re
import unicodedata
from dataclasses import dataclass
from datetime import UTC, datetime
from urllib.parse import urljoin, urlparse
from urllib.robotparser import RobotFileParser

import httpx
from bs4 import BeautifulSoup

from core.config import Settings, get_settings

log = logging.getLogger(__name__)


@dataclass
class FetchedPage:
    url: str
    title: str
    text: str
    retrieved_at: datetime
    ok: bool
    error: str | None = None


def _normalise(text: str) -> str:
    # NFKC folds full-width/half-width Japanese characters; collapse whitespace.
    t = unicodedata.normalize("NFKC", text).lower()
    return re.sub(r"\s+", " ", t).strip()


def verify_excerpt(excerpt: str | None, page_text: str, min_len: int = 12) -> bool:
    """True only if a meaningful excerpt is literally present in the page text."""
    if not excerpt or len(excerpt.strip()) < min_len:
        return False
    return _normalise(excerpt) in _normalise(page_text)


class SourceFetcher:
    def __init__(self, settings: Settings | None = None, transport: httpx.BaseTransport | None = None):
        self.s = settings or get_settings()
        self._transport = transport
        self._robots: dict[str, RobotFileParser | None] = {}  # one robots.txt read per host

    def allowed_by_robots(self, url: str) -> bool:
        parts = urlparse(url)
        host = f"{parts.scheme}://{parts.netloc}"
        if host not in self._robots:
            rp: RobotFileParser | None = None
            try:
                with httpx.Client(timeout=5, transport=self._transport, follow_redirects=True) as c:
                    r = c.get(f"{host}/robots.txt", headers={"User-Agent": self.s.http_user_agent})
                if r.status_code < 400:
                    rp = RobotFileParser()
                    rp.parse(r.text.splitlines())
            except httpx.HTTPError:
                rp = None
            self._robots[host] = rp
        rp = self._robots[host]
        return True if rp is None else rp.can_fetch(self.s.http_user_agent, url)

    def fetch(self, url: str, max_chars: int = 20000) -> FetchedPage:
        page, _ = self._fetch_with_links(url, max_chars)
        return page

    def _fetch_with_links(self, url: str, max_chars: int) -> tuple[FetchedPage, list[tuple[str, str]]]:
        now = datetime.now(UTC)
        if not url.startswith(("http://", "https://")):
            return FetchedPage(url, "", "", now, False, "unsupported URL scheme"), []
        if not self.allowed_by_robots(url):
            return FetchedPage(url, "", "", now, False, "disallowed by robots.txt"), []
        try:
            with httpx.Client(timeout=self.s.fetch_timeout_s, transport=self._transport,
                              follow_redirects=True) as c:
                r = c.get(url, headers={"User-Agent": self.s.http_user_agent,
                                        "Accept-Language": "ja,en;q=0.8"})
            r.raise_for_status()
        except httpx.HTTPError as err:
            return FetchedPage(url, "", "", now, False, str(err)), []
        # Pass bytes so BeautifulSoup honours <meta charset> (many Japanese sites still use Shift_JIS).
        soup = BeautifulSoup(r.content, "html.parser")
        links = [(urljoin(str(r.url), a["href"]), a.get_text(" ", strip=True)) for a in soup.find_all("a", href=True)]
        for tag in soup(["script", "style", "noscript", "svg", "nav", "footer"]):
            tag.decompose()
        title = (soup.title.string or "").strip() if soup.title and soup.title.string else ""
        text = re.sub(r"\s+", " ", soup.get_text(" ")).strip()[:max_chars]
        return FetchedPage(str(r.url), title, text, now, True), links

    def fetch_site(self, url: str, max_pages: int = 3, max_chars_total: int = 30000) -> list[FetchedPage]:
        """Fetch the given page plus up to (max_pages-1) same-site pages about the company.

        Japanese company sites usually keep the useful facts on 会社概要 / 事業内容 / 取扱商品 pages,
        not on the home page, so reading them raises the share of claims we can verify.
        """
        first, links = self._fetch_with_links(url, max_chars_total)
        if not first.ok:
            return [first]
        pages, seen = [first], {first.url.rstrip("/")}
        host = urlparse(first.url).netloc
        budget = max_chars_total - len(first.text)
        for link in rank_company_links(links, host):
            if len(pages) >= max_pages or budget <= 1000:
                break
            if link.rstrip("/") in seen:
                continue
            seen.add(link.rstrip("/"))
            page = self.fetch(link, max_chars=budget)
            if page.ok and page.text:
                pages.append(page)
                budget -= len(page.text)
        return pages


COMPANY_LINK_HINTS = ("会社概要", "企業情報", "会社案内", "事業内容", "事業紹介", "取扱商品", "取扱ブランド",
                      "商品紹介", "about", "company", "profile", "business", "products", "brands")


def rank_company_links(links: list[tuple[str, str]], host: str) -> list[str]:
    """Same-host links whose URL or text suggests a company/business/products page, best first."""
    scored: dict[str, int] = {}
    for href, text in links:
        parts = urlparse(href)
        if parts.scheme not in ("http", "https") or parts.netloc != host:
            continue
        if re.search(r"\.(pdf|jpe?g|png|gif|zip|docx?|xlsx?)$", parts.path, re.I):
            continue
        hay = f"{parts.path} {text}".lower()
        score = sum(1 for h in COMPANY_LINK_HINTS if h.lower() in hay)
        if score:
            clean = href.split("#")[0]
            scored[clean] = max(score, scored.get(clean, 0))
    return [h for h, _ in sorted(scored.items(), key=lambda kv: -kv[1])]
