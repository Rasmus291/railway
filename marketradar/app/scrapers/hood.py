from __future__ import annotations

from urllib.parse import quote

from .firecrawl_base import FirecrawlBaseScraper
from .registry import registry


class HoodScraper(FirecrawlBaseScraper):
    """Scrape hood.de product search results via Firecrawl."""

    SCRAPER_KEY = "hood_de"
    SCRAPER_NAME = "Hood DE"
    DOMAIN = "www.hood.de"
    PRODUCT_URL_REGEX = r"/i/"
    RANK_CATEGORY = "Hood DE"

    @staticmethod
    def _build_search_url(query: str, page: int = 1) -> str:
        encoded = quote(query, safe="")
        url = f"https://www.hood.de/suche.htm?suchbegriff={encoded}"
        if page > 1:
            url += f"&seite={page}"
        return url

    def _extra_data(self, item: dict) -> dict:
        return {}


# Self-register
registry.register(HoodScraper.SCRAPER_KEY, HoodScraper)
