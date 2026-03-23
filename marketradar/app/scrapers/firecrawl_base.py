"""Base class for all Firecrawl-based scrapers.

Provides the standard scrape loop with markdown-based product extraction.
New scrapers only need to define a few class attributes and
``_build_search_url``.

Minimal example::

    class MyShopScraper(FirecrawlBaseScraper):
        SCRAPER_KEY = "my_shop"
        SCRAPER_NAME = "My Shop"
        DOMAIN = "www.myshop.de"

        @staticmethod
        def _build_search_url(query: str, page: int = 1) -> str:
            encoded = quote(query, safe="")
            url = f"https://www.myshop.de/suche?q={encoded}"
            if page > 1:
                url += f"&page={page}"
            return url

    registry.register(MyShopScraper.SCRAPER_KEY, MyShopScraper)
"""

from __future__ import annotations

import abc
import logging

from django.conf import settings

from .base import BaseScraper
from .dataclasses import ScrapedProduct
from .external_id import stable_external_id
from ..shared.markdown_product_parser import (
    parse_products_from_markdown,
    scrape_page_markdown,
)

logger = logging.getLogger(__name__)


class FirecrawlBaseScraper(BaseScraper, abc.ABC):
    """Base class for scrapers that fetch product data via Firecrawl.

    Subclasses **must** define:

    * ``SCRAPER_KEY`` / ``SCRAPER_NAME``
    * ``DOMAIN`` – the website domain (e.g. ``"www.shop-apotheke.com"``)
    * ``_build_search_url(query, page)`` – returns the full search URL

    Subclasses **may** override:

    * ``PRODUCT_URL_REGEX`` – regex that product URLs must match
    * ``RANK_CATEGORY`` – label for ranking (defaults to ``SCRAPER_NAME``)
    * ``_extra_data(item)`` – additional fields for ``extra_data``
    * ``_to_scraped_product(item, page)`` – full product conversion
    """

    DOMAIN: str = ""
    PRODUCT_URL_REGEX: str | None = None
    RANK_CATEGORY: str = ""

    _request_max_pages: int | None = None

    # ── pagination ───────────────────────────────────────────────────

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

    # ── abstract ─────────────────────────────────────────────────────

    @staticmethod
    @abc.abstractmethod
    def _build_search_url(query: str, page: int = 1) -> str:
        """Return the full search URL for *query* and *page*."""
        ...

    # ── scrape loop ──────────────────────────────────────────────────

    def scrape(self, query: str) -> list[ScrapedProduct]:
        app = self._get_firecrawl_app()
        all_products: list[ScrapedProduct] = []
        seen_urls: set[str] = set()
        rank_counter = 0

        for page_num in range(1, self._max_pages() + 1):
            url = self._build_search_url(query, page_num)
            logger.info("%s scrape page %d: %s", self.SCRAPER_NAME, page_num, url)

            md = scrape_page_markdown(app, url)
            if not md:
                logger.info("No markdown on page %d — stopping.", page_num)
                break

            items = parse_products_from_markdown(
                md,
                domain=self.DOMAIN,
                product_url_regex=self.PRODUCT_URL_REGEX,
            )
            if not items:
                logger.info("No products on page %d — stopping.", page_num)
                break

            new_count = 0
            for item in items:
                rank_counter += 1
                product = self._to_scraped_product(item, page_num, rank=rank_counter)
                product.raw_markdown = md
                if product.url and product.url in seen_urls:
                    continue
                if product.url:
                    seen_urls.add(product.url)
                all_products.append(product)
                new_count += 1

            logger.info(
                "Page %d: %d items (%d new, %d total)",
                page_num, len(items), new_count, len(all_products),
            )

        return all_products

    # ── product conversion ───────────────────────────────────────────

    def _to_scraped_product(self, item: dict, page: int, rank: int | None = None) -> ScrapedProduct:
        url = item.get("url", "")
        ext_id = stable_external_id(url, item.get("name", ""))

        return ScrapedProduct(
            external_id=ext_id,
            name=item.get("name", ""),
            url=url,
            seller_name=item.get("brand", ""),
            price=_safe_float(item.get("price")),
            currency="EUR",
            rating=_safe_float(item.get("rating")),
            review_count=_safe_int(item.get("review_count")),
            category=item.get("category", ""),
            rank=rank,
            rank_category=self.RANK_CATEGORY or self.SCRAPER_NAME,
            extra_data={
                "thumbnail": item.get("image_url", ""),
                "price_old": item.get("price_old"),
                "source_page": page,
                **self._extra_data(item),
            },
            raw_item=item,
        )

    def _extra_data(self, item: dict) -> dict:
        """Override to add platform-specific ``extra_data`` fields."""
        return {}

    # ── helpers ───────────────────────────────────────────────────────

    @staticmethod
    def _get_firecrawl_app():
        from firecrawl import FirecrawlApp

        api_key = getattr(settings, "FIRECRAWL_API_KEY", "")
        if not api_key:
            raise ValueError("FIRECRAWL_API_KEY is not configured in Django settings.")
        return FirecrawlApp(api_key=api_key)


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
