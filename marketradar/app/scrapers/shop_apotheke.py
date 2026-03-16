from __future__ import annotations

import hashlib
import logging
from urllib.parse import quote

from django.conf import settings

from .base import BaseScraper
from .dataclasses import ScrapedProduct
from .registry import registry

logger = logging.getLogger(__name__)

# JSON schema for extracting product data from Shop-Apotheke search pages.
_PRODUCT_EXTRACT_SCHEMA = {
    "type": "object",
    "properties": {
        "products": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "name": {"type": "string", "description": "Full product name/title"},
                    "price": {"type": "number", "description": "Price in EUR (numeric, e.g. 29.99)"},
                    "price_old": {"type": "number", "description": "Strikethrough/original price (UVP) if shown"},
                    "url": {"type": "string", "description": "Product detail page URL (absolute)"},
                    "brand": {"type": "string", "description": "Brand or manufacturer name"},
                    "rating": {"type": "number", "description": "Average rating (0-5 scale)"},
                    "review_count": {"type": "integer", "description": "Number of reviews/ratings"},
                    "image_url": {"type": "string", "description": "Product image URL"},
                    "pzn": {"type": "string", "description": "PZN (Pharmazentralnummer) if shown"},
                    "dosage_form": {"type": "string", "description": "Dosage form (Kapseln, Tabletten, Tropfen, etc.)"},
                    "package_size": {"type": "string", "description": "Package size (e.g. 60 Stk, 500 ml)"},
                },
            },
        },
    },
}


class ShopApothekeScraper(BaseScraper):
    """Scrape shop-apotheke.com product search results via Firecrawl.

    Builds the shop-apotheke.com search URL from the keyword and uses
    Firecrawl's extract mode to pull structured product data.
    """

    SCRAPER_KEY = "shop_apotheke"
    SCRAPER_NAME = "Shop Apotheke"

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
            logger.info("Shop-Apotheke scrape page %d: %s", page_num, url)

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
        url = f"https://www.shop-apotheke.com/search?q={encoded}"
        if page > 1:
            url += f"&p={page}"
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
            rating=_safe_float(item.get("rating")),
            review_count=_safe_int(item.get("review_count")),
            category=item.get("dosage_form", ""),
            rank=None,
            rank_category="Shop Apotheke",
            extra_data={
                "thumbnail": item.get("image_url", ""),
                "pzn": item.get("pzn", ""),
                "package_size": item.get("package_size", ""),
                "price_old": item.get("price_old"),
                "source_page": page,
            },
            raw_item=item,
        )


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
registry.register(ShopApothekeScraper.SCRAPER_KEY, ShopApothekeScraper)
