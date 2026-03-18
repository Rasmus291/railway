from __future__ import annotations

from urllib.parse import quote

from .firecrawl_base import FirecrawlBaseScraper
from .registry import registry


class DecathlonScraper(FirecrawlBaseScraper):
    """Scrape decathlon.de product search results via Firecrawl."""

    SCRAPER_KEY = "decathlon_de"
    SCRAPER_NAME = "Decathlon DE"
    DOMAIN = "www.decathlon.de"
    PRODUCT_URL_REGEX = r"/p/|/\d+-\d+\.html"
    RANK_CATEGORY = "Decathlon DE"

    @staticmethod
    def _build_search_url(query: str, page: int = 1) -> str:
        encoded = quote(query, safe="")
        url = f"https://www.decathlon.de/search?Ntt={encoded}"
        if page > 1:
            url += f"&page={page}"
        return url


# Self-register
registry.register(DecathlonScraper.SCRAPER_KEY, DecathlonScraper)
