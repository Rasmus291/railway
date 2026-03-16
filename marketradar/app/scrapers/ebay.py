from __future__ import annotations

from .dataclasses import ScrapedProduct
from .serpapi_base import SerpApiBaseScraper
from .registry import registry


class EbayScraper(SerpApiBaseScraper):
    SCRAPER_KEY = "ebay_de"
    SCRAPER_NAME = "eBay DE"
    ENGINE = "ebay"

    def scrape(self, query: str) -> list[ScrapedProduct]:
        items = self._search_all_pages(
            {"_nkw": query, "ebay_domain": "ebay.de"},
            results_key="organic_results",
        )
        results: list[ScrapedProduct] = []

        for item in items:
            results.append(
                ScrapedProduct(
                    external_id=item.get("product_id", ""),
                    name=item.get("title", ""),
                    url=item.get("link", ""),
                    seller_name=_extract_seller(item.get("seller")),
                    price=_parse_price(item.get("price")),
                    currency="EUR",
                    rating=_safe_float(item.get("rating")),
                    review_count=_safe_int(item.get("reviews")),
                    category="",
                    rank=None,
                    rank_category="",
                    exact_sales=_safe_int(item.get("extracted_quantity_sold")),
                    extra_data={
                        "condition": item.get("condition", ""),
                        "thumbnail": item.get("thumbnail", ""),
                        "shipping": _shipping_text(item.get("shipping")),
                        "sponsored": item.get("sponsored", False),
                    },
                    raw_item=item,
                )
            )
        return results


def _parse_price(value) -> float | None:
    """Extract price from eBay price dict or range."""
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, dict):
        # Single price: {"raw": "€29,99", "extracted": 29.99}
        if "extracted" in value:
            return _safe_float(value["extracted"])
        # Range price: {"from": {...}, "to": {...}}
        if "from" in value:
            return _safe_float(value["from"].get("extracted"))
    return None


def _extract_seller(value) -> str:
    """Extract seller name from eBay seller field (dict or string)."""
    if value is None:
        return ""
    if isinstance(value, str):
        return value
    if isinstance(value, dict):
        return value.get("name", value.get("username", ""))
    return str(value)


def _shipping_text(value) -> str:
    """Normalize shipping info (can be string or dict)."""
    if value is None:
        return ""
    if isinstance(value, str):
        return value
    if isinstance(value, dict):
        return value.get("raw", "")
    return str(value)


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
registry.register(EbayScraper.SCRAPER_KEY, EbayScraper)
