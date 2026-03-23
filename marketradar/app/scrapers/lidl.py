from __future__ import annotations

import logging
from urllib.parse import quote

from .base import BaseScraper
from .dataclasses import ScrapedProduct
from .external_id import stable_external_id
from .registry import registry
from ..shared.markdown_product_parser import (
    scrape_page_markdown,
    parse_products_from_markdown,
)

logger = logging.getLogger(__name__)


class LidlScraper(BaseScraper):
    """Scrape lidl.de product search results via Firecrawl."""

    SCRAPER_KEY = "lidl_de"
    SCRAPER_NAME = "Lidl DE"
    DOMAIN = "www.lidl.de"
    PRODUCT_URL_REGEX = r"/p/"
    RANK_CATEGORY = "Lidl DE"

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
        from django.conf import settings
        return int(getattr(settings, "SCRAPER_MAX_PAGES", 1))

    @staticmethod
    def _build_search_url(query: str, page: int = 1) -> str:
        encoded = quote(query, safe="")
        url = f"https://www.lidl.de/q/search?q={encoded}"
        if page > 1:
            url += f"&page={page}"
        return url

    def scrape(self, query: str) -> list[ScrapedProduct]:
        """Scrape Lidl.de using Firecrawl in markdown + HTML mode.

        Lidl is a single-page app (SPA) where products are rendered in HTML
        but not always in markdown. This scraper:
        1. Fetches both markdown and HTML from Firecrawl
        2. Tries to parse products from markdown first
        3. Falls back to parsing product URLs from the HTML response
        """
        app = self._get_firecrawl_app()
        all_products: list[ScrapedProduct] = []
        seen_urls: set[str] = set()

        for page_num in range(1, self._max_pages() + 1):
            url = self._build_search_url(query, page_num)
            logger.info("Lidl scrape page %d: %s", page_num, url)

            # Fetch both markdown and HTML (Lidl is an SPA)
            md, html = scrape_page_markdown(app, url, include_html=True)
            if not md and not html:
                logger.info("No markdown or HTML on page %d — stopping.", page_num)
                break

            # Try markdown-based parsing first
            items = parse_products_from_markdown(
                md,
                domain=self.DOMAIN,
                product_url_regex=self.PRODUCT_URL_REGEX,
                html=html,  # Include HTML for enrichment
            )

            # Fallback: if markdown parsing failed, extract from HTML directly
            if not items and html:
                logger.info("Markdown parsing found no products on page %d; trying HTML", page_num)
                items = self._extract_from_html(html)

            if not items:
                logger.info("No products on page %d — stopping.", page_num)
                break

            new_count = 0
            for item in items:
                product = ScrapedProduct(
                    external_id=stable_external_id(item['url'], item['name']),
                    name=item.get('name', ''),
                    url=item['url'],
                    seller_name="Lidl",
                    price=self._safe_float(item.get('price')),
                    currency="EUR",
                    rating=self._safe_float(item.get('rating')),
                    review_count=self._safe_int(item.get('review_count')),
                    category="",
                    rank=None,
                    rank_category=self.RANK_CATEGORY,
                    extra_data={
                        "thumbnail": item.get('image_url', ''),
                        "source_page": page_num,
                    },
                    raw_item=item,
                )
                if product.url and product.url not in seen_urls:
                    seen_urls.add(product.url)
                    all_products.append(product)
                    new_count += 1

            logger.info(
                "Page %d: %d items (%d new, %d total)",
                page_num, len(items), new_count, len(all_products),
            )

        return all_products

    @staticmethod
    def _get_firecrawl_app():
        """Return a FirecrawlApp instance for scraping."""
        from firecrawl import FirecrawlApp
        from django.conf import settings

        api_key = getattr(settings, "FIRECRAWL_API_KEY", "")
        if not api_key:
            raise ValueError("FIRECRAWL_API_KEY is not configured in Django settings.")
        return FirecrawlApp(api_key=api_key)

    @staticmethod
    def _extract_from_html(html: str) -> list[dict]:
        """Parse product links directly from Lidl HTML (SPA fallback)."""
        import re

        products: list[dict] = []
        seen_urls: set[str] = set()

        # Extract product links from href attributes; Lidl uses /p/<product-id> paths
        pattern = r'href=["\']((?:https?://)?/p/[^"\']+)["\']'
        for m in re.finditer(pattern, html):
            url = m.group(1).strip()
            if not url.startswith('http'):
                url = f"https://www.lidl.de{url}"

            # Extract product name from nearby text (usually in sibling elements or data attributes)
            # For now, extract from common product name patterns in the HTML
            # (Lid uses product names in data attributes or heading tags nearby)
            name_match = re.search(r'(?:title|aria-label|alt)=["\']([^"\']{10,200})["\']', html)
            if not name_match:
                # Fallback: use product ID from URL as name
                id_match = re.search(r'/p/([^/]+)', url)
                name = id_match.group(1) if id_match else "Product"
            else:
                name = name_match.group(1).strip()

            if url not in seen_urls:
                seen_urls.add(url)
                products.append({
                    'name': name,
                    'url': url,
                    'price': None,
                    'price_old': None,
                    'rating': None,
                    'review_count': None,
                    'image_url': '',
                })

        return products

    @staticmethod
    def _safe_float(value) -> float | None:
        try:
            return float(value) if value is not None else None
        except (TypeError, ValueError):
            return None

    @staticmethod
    def _safe_int(value) -> int | None:
        try:
            return int(value) if value is not None else None
        except (TypeError, ValueError):
            return None


# Self-register
registry.register(LidlScraper.SCRAPER_KEY, LidlScraper)
