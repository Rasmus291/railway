from __future__ import annotations

from urllib.parse import quote

from .firecrawl_base import FirecrawlBaseScraper
from .registry import registry


class KauflandScraper(FirecrawlBaseScraper):
    """Scrape kaufland.de product search results via Firecrawl."""

    SCRAPER_KEY = "kaufland_de"
    SCRAPER_NAME = "Kaufland DE"
    DOMAIN = "www.kaufland.de"
    PRODUCT_URL_REGEX = r"/product/"
    RANK_CATEGORY = "Kaufland DE"

    @staticmethod
    def _build_search_url(query: str, page: int = 1) -> str:
        encoded = quote(query, safe="")
        url = f"https://www.kaufland.de/item/search/?search_value={encoded}"
        if page > 1:
            url += f"&page={page}"
        return url

    def _extra_data(self, item: dict) -> dict:
        return {}


# Self-register
registry.register(KauflandScraper.SCRAPER_KEY, KauflandScraper)
