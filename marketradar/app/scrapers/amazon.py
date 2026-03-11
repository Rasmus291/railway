from __future__ import annotations

from .dataclasses import ScrapedProduct
from .serpapi_base import SerpApiBaseScraper
from .registry import registry


class AmazonScraper(SerpApiBaseScraper):
    SCRAPER_KEY = "amazon_de"
    SCRAPER_NAME = "Amazon DE"
    ENGINE = "amazon"

    def scrape(self, query: str) -> list[ScrapedProduct]:
        items = self._search_all_pages(
            {"k": query, "amazon_domain": "amazon.de"},
            results_key="organic_results",
        )
        results: list[ScrapedProduct] = []

        for item in items:
            results.append(
                ScrapedProduct(
                    external_id=item.get("asin", ""),
                    name=item.get("title", ""),
                    url=item.get("link", ""),
                    seller_name=item.get("seller", "") or item.get("brand", ""),
                    price=_parse_price(
                        item.get("extracted_price", item.get("price"))
                    ),
                    currency="EUR",
                    rating=_safe_float(item.get("rating")),
                    review_count=_safe_int(item.get("reviews")),
                    category="",
                    rank=_safe_int(item.get("position")),
                    rank_category=_extract_bsr_category(item),
                    exact_sales=None,
                    min_sales=_parse_bought_last_month(item.get("bought_last_month", "")),
                    extra_data={
                        "is_prime": item.get("is_prime", False),
                        "thumbnail": item.get("thumbnail", ""),
                        "bought_last_month_raw": item.get("bought_last_month", ""),
                        "bsr": item.get("best_sellers_rank", item.get("global_rating", "")),
                    },
                    raw_item=item,
                )
            )
        return results


def _parse_price(value) -> float | None:
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    cleaned = str(value).replace("\u20ac", "").replace(",", ".").strip()
    try:
        return float(cleaned)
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


def _extract_bsr_category(item: dict) -> str:
    """Extract BSR category from Amazon item data."""
    bsr = item.get("best_sellers_rank")
    if isinstance(bsr, list) and bsr:
        return bsr[0].get("category", "")
    if isinstance(bsr, dict):
        return bsr.get("category", "")
    return ""


def _parse_bought_last_month(value) -> int | None:
    """Parse Amazon 'bought_last_month' string like '1K+ bought in past month' to int."""
    if not value:
        return None
    text = str(value).lower().replace(",", "").replace(".", "").strip()
    import re
    match = re.search(r"(\d+)\s*k\+?", text)
    if match:
        return int(match.group(1)) * 1000
    match = re.search(r"(\d+)", text)
    if match:
        return int(match.group(1))
    return None


# Self-register
registry.register(AmazonScraper.SCRAPER_KEY, AmazonScraper)
