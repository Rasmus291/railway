from __future__ import annotations

from urllib.parse import quote

from .firecrawl_base import FirecrawlBaseScraper
from .registry import registry


class ShopApothekeScraper(FirecrawlBaseScraper):
    """Scrape shop-apotheke.com product search results via Firecrawl."""

    SCRAPER_KEY = "shop_apotheke"
    SCRAPER_NAME = "Shop Apotheke"
    DOMAIN = "www.shop-apotheke.com"
    RANK_CATEGORY = "Shop Apotheke"

    @staticmethod
    def _build_search_url(query: str, page: int = 1) -> str:
        encoded = quote(query, safe="")
        url = f"https://www.shop-apotheke.com/search?q={encoded}"
        if page > 1:
            url += f"&p={page}"
        return url

    def _extra_data(self, item: dict) -> dict:
        return {
            "pzn": item.get("pzn", ""),
            "package_size": item.get("package_size", ""),
            "price_old": item.get("price_old"),
        }


# Self-register
registry.register(ShopApothekeScraper.SCRAPER_KEY, ShopApothekeScraper)
