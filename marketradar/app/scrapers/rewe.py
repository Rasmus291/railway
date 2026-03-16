from __future__ import annotations

import hashlib
import logging
from urllib.parse import quote

from django.conf import settings

from .base import BaseScraper
from .dataclasses import ScrapedProduct
from .registry import registry

logger = logging.getLogger(__name__)

_PRODUCT_EXTRACT_SCHEMA = {
    "type": "object",
    "properties": {
        "products": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "name": {"type": "string", "description": "Full product name/title"},
                    "price": {"type": "number", "description": "Price in EUR (numeric, e.g. 2.99)"},
                    "price_per_unit": {"type": "string", "description": "Price per unit (e.g. '1kg = 5,98 €')"},
                    "url": {"type": "string", "description": "Product detail page URL (absolute)"},
                    "brand": {"type": "string", "description": "Brand or manufacturer name"},
                    "image_url": {"type": "string", "description": "Product image URL"},
                    "weight": {"type": "string", "description": "Product weight or volume (e.g. 500g, 1l)"},
                    "category": {"type": "string", "description": "Product category if shown"},
                },
            },
        },
    },
}


class ReweScraper(BaseScraper):
    """Scrape rewe.de product search results via Firecrawl."""

    SCRAPER_KEY = "rewe_de"
    SCRAPER_NAME = "REWE DE"

    _request_max_pages: int | None = None

    def set_max_pages(self, max_pages) -> None:
        if max_pages in (None, ""):
            self._request_max_pages = None
            return
        if isinstance(max_pages, str) and max_pages.strip().lower() == "all":
            import sys
            self._request_max_pages = sys.maxsize
            return
        value = int(max_pages)
        if value < 1:
            raise ValueError("max_pages must be >= 1")
        self._request_max_pages = value

    def _max_pages(self) -> int:
        if self._request_max_pages is not None:
            return self._request_max_pages
        return int(getattr(settings, "SCRAPER_MAX_PAGES", 1))

    def scrape(self, query: str) -> list[ScrapedProduct]:
        from firecrawl import FirecrawlApp

        api_key = getattr(settings, "FIRECRAWL_API_KEY", "")
        if not api_key:
            raise ValueError("FIRECRAWL_API_KEY is not configured in Django settings.")

        app = FirecrawlApp(api_key=api_key)
        max_pages = self._max_pages()
        all_products: list[ScrapedProduct] = []
        seen_urls: set[str] = set()

        for page_num in range(1, max_pages + 1):
            url = self._build_search_url(query, page_num)
            logger.info("REWE scrape page %d: %s", page_num, url)

            try:
                result = app.scrape_url(url, params={
                    "formats": ["markdown", "extract"],
                    "extract": {"schema": _PRODUCT_EXTRACT_SCHEMA},
                    "timeout": 60000,
                })
            except Exception as exc:
                logger.warning("Firecrawl failed for %s: %s", url, exc)
                break

            items = self._parse_extract_result(result)
            if not items:
                logger.info("No products found on page %d — stopping.", page_num)
                break

            new_count = 0
            for item in items:
                product = self._to_scraped_product(item, page_num)
                if product.url and product.url in seen_urls:
                    continue
                if product.url:
                    seen_urls.add(product.url)
                all_products.append(product)
                new_count += 1

            logger.info(
                "Page %d: %d products (%d new, %d total)",
                page_num, len(items), new_count, len(all_products),
            )

        return all_products

    @staticmethod
    def _build_search_url(query: str, page: int = 1) -> str:
        encoded = quote(query, safe="")
        url = f"https://www.rewe.de/suche/?search={encoded}"
        if page > 1:
            url += f"&page={page}"
        return url

    @staticmethod
    def _parse_extract_result(result) -> list[dict]:
        if isinstance(result, dict):
            extract = result.get("extract", {})
        else:
            extract = getattr(result, "extract", None) or {}
        if isinstance(extract, dict):
            return extract.get("products", [])
        return []

    @staticmethod
    def _to_scraped_product(item: dict, page: int) -> ScrapedProduct:
        url = item.get("url", "")
        if url:
            ext_id = hashlib.md5(url.encode()).hexdigest()[:16]
        else:
            ext_id = hashlib.md5(item.get("name", "").encode()).hexdigest()[:16]

        return ScrapedProduct(
            external_id=ext_id,
            name=item.get("name", ""),
            url=url,
            seller_name=item.get("brand", ""),
            price=_safe_float(item.get("price")),
            currency="EUR",
            rating=None,
            review_count=None,
            category=item.get("category", ""),
            rank=None,
            rank_category="REWE DE",
            extra_data={
                "thumbnail": item.get("image_url", ""),
                "weight": item.get("weight", ""),
                "price_per_unit": item.get("price_per_unit", ""),
                "source_page": page,
            },
            raw_item=item,
        )


def _safe_float(value) -> float | None:
    try:
        return float(value) if value is not None else None
    except (TypeError, ValueError):
        return None


# Self-register
registry.register(ReweScraper.SCRAPER_KEY, ReweScraper)
