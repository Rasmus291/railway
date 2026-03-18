from __future__ import annotations

from urllib.parse import quote

from .firecrawl_base import FirecrawlBaseScraper
from .registry import registry


class ReweScraper(FirecrawlBaseScraper):
    """Scrape rewe.de product search results via Firecrawl."""

    SCRAPER_KEY = "rewe_de"
    SCRAPER_NAME = "REWE DE"
    DOMAIN = "www.rewe.de"
    RANK_CATEGORY = "REWE DE"

    @staticmethod
    def _build_search_url(query: str, page: int = 1) -> str:
        encoded = quote(query, safe="")
        url = f"https://www.rewe.de/suche/?search={encoded}"
        if page > 1:
            url += f"&page={page}"
        return url

    def _extra_data(self, item: dict) -> dict:
        return {
            "weight": item.get("weight", ""),
            "price_per_unit": item.get("price_per_unit", ""),
        }


# Self-register
registry.register(ReweScraper.SCRAPER_KEY, ReweScraper)
