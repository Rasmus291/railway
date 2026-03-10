from __future__ import annotations

from .dataclasses import ScrapedProduct
from .serpapi_base import SerpApiBaseScraper
from .registry import registry


class AmazonScraper(SerpApiBaseScraper):
    SCRAPER_KEY = "amazon_de"
    SCRAPER_NAME = "Amazon DE"
    ENGINE = "amazon"

    def scrape(self, query: str) -> list[ScrapedProduct]:
        raw = self._search({"search_term": query, "amazon_domain": "amazon.de"})
        results: list[ScrapedProduct] = []

        for item in raw.get("organic_results", []):
            results.append(
                ScrapedProduct(
                    external_id=item.get("asin", ""),
                    name=item.get("title", ""),
                    url=item.get("link", ""),
                    price=_parse_price(item.get("price", {}).get("raw")),
                    currency=item.get("price", {}).get("currency", "EUR"),
                    rating=_safe_float(item.get("rating")),
                    review_count=_safe_int(
                        item.get("reviews", {}).get("total_reviews")
                    ),
                    category=item.get("section", {}).get("title", ""),
                    extra_data={
                        "is_prime": item.get("is_prime", False),
                        "thumbnail": item.get("thumbnail", ""),
                    },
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


# Self-register
registry.register(AmazonScraper.SCRAPER_KEY, AmazonScraper)
