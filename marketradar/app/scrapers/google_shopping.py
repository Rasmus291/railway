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
            extra_results_keys=["ads"],
        )
        results: list[ScrapedProduct] = []
        seen_ids: set[str] = set()

        for item in items:
            ext_id = str(item.get("product_id", item.get("position", "")))
            if ext_id in seen_ids:
                continue
            seen_ids.add(ext_id)

            is_ad = item.get("_is_ad", False)
            extra = {
                "thumbnail": item.get("thumbnail", ""),
            }
            snippet = item.get("snippet", "")
            if snippet:
                extra["description"] = snippet
            if is_ad:
                extra["is_ad"] = True

            results.append(
                ScrapedProduct(
                    external_id=ext_id,
                    name=item.get("title", ""),
                    url=item.get("product_link", item.get("link", "")),
                    seller_name=item.get("source", ""),
                    price=_parse_price(item.get("extracted_price")),
                    currency=item.get("currency", "EUR"),
                    rating=_safe_float(item.get("rating")),
                    review_count=_safe_int(item.get("reviews")),
                    category=snippet,
                    rank=_safe_int(item.get("position")),
                    rank_category="Google Shopping (Ad)" if is_ad else "Google Shopping",
                    extra_data=extra,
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
