from __future__ import annotations

from urllib.parse import quote

from .firecrawl_base import FirecrawlBaseScraper
from .registry import registry


class LidlScraper(FirecrawlBaseScraper):
    """Scrape lidl.de product search results via Firecrawl."""

    SCRAPER_KEY = "lidl_de"
    SCRAPER_NAME = "Lidl DE"
    DOMAIN = "www.lidl.de"
    PRODUCT_URL_REGEX = r"/p/"
    RANK_CATEGORY = "Lidl DE"

    @staticmethod
    def _build_search_url(query: str, page: int = 1) -> str:
        encoded = quote(query, safe="")
        url = f"https://www.lidl.de/q/search?q={encoded}"
        if page > 1:
            url += f"&page={page}"
        return url


# Self-register
registry.register(LidlScraper.SCRAPER_KEY, LidlScraper)
