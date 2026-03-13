"""Google Search Products scraper.

Uses SerpAPI's regular ``google`` engine in two phases:

1. **Immersive products** — the shopping widget Google shows on regular
   search results (``immersive_products`` key).  These are the prominent
   product tiles that include both organic and sponsored/PLA items.

2. **Shopping tab fallback** — if phase 1 returns no results, falls back
   to ``google`` engine with ``tbm=shop`` (equivalent to the Google
   Shopping tab) and extracts ``shopping_results``.

This gives the broadest possible product coverage from Google search.
"""

from __future__ import annotations

import logging

from .dataclasses import ScrapedProduct
from .serpapi_base import SerpApiBaseScraper
from .registry import registry

logger = logging.getLogger(__name__)


class GoogleSearchProductsScraper(SerpApiBaseScraper):
    SCRAPER_KEY = "google_search_products"
    SCRAPER_NAME = "Google Suche (Produkte)"
    ENGINE = "google"

    def scrape(self, query: str) -> list[ScrapedProduct]:
        results: list[ScrapedProduct] = []
        seen_ids: set[str] = set()

        # Phase 1: Try immersive_products from regular Google search
        params = {"q": query, "gl": "de", "hl": "de", "num": 20}
        raw = self._search(params)
        items = raw.get("immersive_products", [])

        if items:
            logger.info("Found %d immersive_products for '%s'", len(items), query)
            for i, item in enumerate(items):
                p = self._parse_item(item, i, "Google Suche", "immersive_products", seen_ids)
                if p:
                    results.append(p)

        # Phase 2: Fallback to Shopping tab if no immersive products
        if not results:
            logger.info("No immersive_products for '%s', falling back to tbm=shop", query)
            shop_params = {"q": query, "gl": "de", "hl": "de", "tbm": "shop"}
            shop_raw = self._search(shop_params)
            shop_items = shop_raw.get("shopping_results", [])
            logger.info("Found %d shopping_results via tbm=shop for '%s'", len(shop_items), query)

            for i, item in enumerate(shop_items):
                p = self._parse_item(item, i, "Google Shopping (Suche)", "shopping_tab", seen_ids)
                if p:
                    results.append(p)

        return results

    def _parse_item(
        self, item: dict, index: int, rank_cat: str, source_type: str, seen_ids: set[str]
    ) -> ScrapedProduct | None:
        """Parse a single product item from immersive_products or shopping_results."""
        title = item.get("title", "")
        source = item.get("source", "")

        # Use product_id if available (shopping_results), else hash
        ext_id = str(item.get("product_id", "")) or _build_id(title, source)
        if not ext_id or ext_id in seen_ids:
            return None
        seen_ids.add(ext_id)

        return ScrapedProduct(
            external_id=ext_id,
            name=title,
            url=item.get("product_link", item.get("link", "")),
            seller_name=source,
            price=_parse_price(item.get("extracted_price")),
            currency=item.get("currency", "EUR"),
            rating=_safe_float(item.get("rating")),
            review_count=_safe_int(item.get("reviews")),
            category=item.get("snippet", ""),
            rank=_safe_int(item.get("position")) or (index + 1),
            rank_category=rank_cat,
            extra_data={
                "thumbnail": item.get("thumbnail", ""),
                "source_type": source_type,
                "tag": item.get("tag", ""),
            },
            raw_item=item,
        )


def _build_id(title: str, source: str) -> str:
    """Build a stable external ID from title + source."""
    if not title:
        return ""
    import hashlib

    key = f"{title.strip().lower()}|{source.strip().lower()}"
    return hashlib.md5(key.encode("utf-8")).hexdigest()[:16]


def _parse_price(value) -> float | None:
    if value is None:
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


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
registry.register(GoogleSearchProductsScraper.SCRAPER_KEY, GoogleSearchProductsScraper)
