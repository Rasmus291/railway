"""Etsy DE scraper via SerpApi (Google ``site:etsy.com``).

Etsy blocks Firecrawl's headless browser (ERR_ABORTED), so this scraper
uses SerpApi's Google engine to find Etsy product listings indexed by
Google.  Product data (price, rating, reviews) comes from Google's
rich snippets when available, with fallback extraction from snippet text
and the ``extensions`` string array.
"""

from __future__ import annotations

import logging
import re

from .dataclasses import ScrapedProduct
from .serpapi_base import SerpApiBaseScraper
from .registry import registry

logger = logging.getLogger(__name__)

_LISTING_RE = re.compile(r"/listing/(\d+)")

# Price patterns: "12,99 €", "EUR 12.99", "ab 4,50 €", "Preis: 12,99€"
_PRICE_RE = re.compile(
    r"(?:ab|Ab|from|Preis:?\s*)?"
    r"(\d{1,6}[.,]\d{2})\s*(?:€|EUR)"
    r"|(?:€|EUR)\s*(\d{1,6}[.,]\d{2})",
)

# Rating patterns: "4,9(3.576)", "4.9 (123)", "★ 4.5"
_RATING_RE = re.compile(r"(\d[.,]\d)\s*\(")
_REVIEWS_RE = re.compile(r"\((\d[\d.]*)\)")

# Category from displayed_link: "etsy.com › ... › Hautpflege › Gesichtspflege"
_CATEGORY_RE = re.compile(r"›\s*(?:\.{3}|…)\s*›\s*(.+?)(?:\s*›\s*(.+))?$")


class EtsyScraper(SerpApiBaseScraper):
    """Scrape Etsy DE product listings via SerpApi Google search.

    Uses ``site:etsy.com/de/listing`` to restrict results to German Etsy
    product pages (skips category/market pages).  Leverages the base class
    ``_search_all_pages()`` for robust pagination.
    """

    SCRAPER_KEY = "etsy_de"
    SCRAPER_NAME = "Etsy DE"
    ENGINE = "google"

    def scrape(self, query: str) -> list[ScrapedProduct]:
        params = {
            "q": f"{query} site:etsy.com/de/listing",
            "gl": "de",
            "hl": "de",
            "num": 20,
        }

        all_items = self._search_all_pages(params, results_key="organic_results")

        results: list[ScrapedProduct] = []
        seen_ids: set[str] = set()

        for item in all_items:
            link = item.get("link", "")
            m = _LISTING_RE.search(link)
            if not m:
                continue

            ext_id = m.group(1)
            if ext_id in seen_ids:
                continue
            seen_ids.add(ext_id)

            price, currency, rating, review_count = _extract_product_data(item)
            category = _extract_category(item)

            results.append(
                ScrapedProduct(
                    external_id=ext_id,
                    name=item.get("title", ""),
                    url=link,
                    seller_name=item.get("source", ""),
                    price=price,
                    currency=currency,
                    rating=rating,
                    review_count=review_count,
                    category=category,
                    rank=_safe_int(item.get("position")),
                    rank_category="Etsy DE",
                    extra_data={
                        "thumbnail": item.get("thumbnail", ""),
                        "description": item.get("snippet", ""),
                    },
                    raw_item=item,
                )
            )

        return results


def _extract_product_data(item: dict) -> tuple[float | None, str, float | None, int | None]:
    """Extract price, currency, rating, review_count from a Google result.

    Tries structured ``rich_snippet.bottom.detected_extensions`` first,
    then falls back to parsing the ``extensions`` string list and
    finally the snippet text.
    """
    rich = (item.get("rich_snippet") or {}).get("bottom", {})
    detected = rich.get("detected_extensions", {})

    # ── Structured data (best case) ──
    price = _safe_float(detected.get("price"))
    currency = _normalize_currency(detected.get("currency"))
    rating = _safe_float(detected.get("rating"))
    review_count = _safe_int(detected.get("reviews"))

    # ── Fallback: parse extensions string list ──
    extensions = rich.get("extensions", [])
    if extensions and (price is None or rating is None):
        ext_text = " ".join(str(e) for e in extensions)
        if price is None:
            price = _extract_price(ext_text)
        if rating is None:
            rating = _extract_rating(ext_text)
        if review_count is None:
            review_count = _extract_reviews(ext_text)

    # ── Fallback: parse snippet text ──
    if price is None or rating is None:
        snippet = item.get("snippet", "")
        if price is None:
            price = _extract_price(snippet)
        if rating is None:
            rating = _extract_rating(snippet)
        if review_count is None:
            review_count = _extract_reviews(snippet)

    return price, currency, rating, review_count


def _extract_price(text: str) -> float | None:
    m = _PRICE_RE.search(text)
    if m:
        raw = (m.group(1) or m.group(2)).replace(",", ".")
        return _safe_float(raw)
    return None


def _extract_rating(text: str) -> float | None:
    m = _RATING_RE.search(text)
    if m:
        return _safe_float(m.group(1).replace(",", "."))
    return None


def _extract_reviews(text: str) -> int | None:
    m = _REVIEWS_RE.search(text)
    if m:
        raw = m.group(1).replace(".", "")
        return _safe_int(raw)
    return None


def _extract_category(item: dict) -> str:
    displayed = item.get("displayed_link", "")
    m = _CATEGORY_RE.search(displayed)
    if m:
        parts = [p.strip() for p in (m.group(1), m.group(2)) if p and p.strip()]
        return " > ".join(parts)
    return ""


def _normalize_currency(value) -> str:
    if not value:
        return "EUR"
    mapping = {"€": "EUR", "euro": "EUR", "$": "USD", "£": "GBP"}
    return mapping.get(str(value).strip().lower(), str(value).strip().upper())


def _safe_float(value) -> float | None:
    try:
        return float(value) if value is not None else None
    except (TypeError, ValueError):
        return None


def _safe_int(value) -> int | None:
    try:
        return int(value) if value is not None else None
    except (TypeError, ValueError):
        return None


# Self-register
registry.register(EtsyScraper.SCRAPER_KEY, EtsyScraper)
