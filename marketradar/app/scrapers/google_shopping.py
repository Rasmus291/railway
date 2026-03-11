from __future__ import annotations

from .dataclasses import ScrapedProduct
from .serpapi_base import SerpApiBaseScraper
from .registry import registry


class GoogleShoppingScraper(SerpApiBaseScraper):
    SCRAPER_KEY = "google_shopping"
    SCRAPER_NAME = "Google Shopping"
    ENGINE = "google_shopping"

    def scrape(self, query: str) -> list[ScrapedProduct]:
        items = self._search_all_pages(
            {"q": query, "gl": "de", "hl": "de"},
            results_key="shopping_results",
        )
        results: list[ScrapedProduct] = []

        for item in items:
            results.append(
                ScrapedProduct(
                    external_id=str(item.get("product_id", item.get("position", ""))),
                    name=item.get("title", ""),
                    url=item.get("product_link", item.get("link", "")),
                    seller_name=item.get("source", ""),
                    price=_parse_price(item.get("extracted_price")),
                    currency=item.get("currency", "EUR"),
                    rating=_safe_float(item.get("rating")),
                    review_count=_safe_int(item.get("reviews")),
                    category=item.get("snippet", ""),
                    rank=_safe_int(item.get("position")),
                    rank_category="Google Shopping",
                    extra_data={
                        "thumbnail": item.get("thumbnail", ""),
                    },
                    raw_item=item,
                )
            )
        return results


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
registry.register(GoogleShoppingScraper.SCRAPER_KEY, GoogleShoppingScraper)
