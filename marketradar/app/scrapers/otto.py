from __future__ import annotations

import hashlib
import logging
from urllib.parse import quote

from django.conf import settings

from .base import BaseScraper
from .dataclasses import ScrapedProduct
from .registry import registry
from ..shared.markdown_product_parser import (
    is_placeholder_image,
    parse_image_blocks,
    parse_link_urls,
    merge_products_with_urls,
    scrape_page_markdown,
)

logger = logging.getLogger(__name__)


class OttoScraper(BaseScraper):
    """Scrape Otto.de product search results via Firecrawl.

    Builds the Otto.de search URL from the keyword and uses Firecrawl's
    extract mode to pull structured product data directly from the page.
    """

    SCRAPER_KEY = "otto_de"
    SCRAPER_NAME = "Otto DE"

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
        """Scrape Otto.de using dual-mode Firecrawl requests per page.

        1. JS-rendered scrape  → product cards with names, prices, reviews
        2. Static scrape       → product URLs from markdown links
        3. Merge both by name  → complete product data
        """
        from firecrawl import FirecrawlApp

        api_key = getattr(settings, "FIRECRAWL_API_KEY", "")
        if not api_key:
            raise ValueError("FIRECRAWL_API_KEY is not configured in Django settings.")

        app = FirecrawlApp(api_key=api_key)
        max_pages = self._max_pages()
        all_products: list[ScrapedProduct] = []
        seen_urls: set[str] = set()
        seen_names: set[str] = set()

        js_actions = [
            {"type": "wait", "milliseconds": 2000},
            {"type": "scroll", "direction": "down", "amount": 3000},
            {"type": "wait", "milliseconds": 1500},
            {"type": "scroll", "direction": "down", "amount": 3000},
            {"type": "wait", "milliseconds": 1500},
            {"type": "scroll", "direction": "down", "amount": 3000},
            {"type": "wait", "milliseconds": 1000},
        ]

        for page_num in range(1, max_pages + 1):
            url = self._build_search_url(query, page_num)
            logger.info("Otto scrape page %d: %s", page_num, url)

            # ── JS scrape: product cards with names, prices, reviews ──
            js_md = scrape_page_markdown(app, url, actions=js_actions)
            js_items = parse_image_blocks(js_md, image_domain_pattern=r'i\.otto\.de')
            logger.info("JS scrape page %d: %d products", page_num, len(js_items))

            # ── Static scrape: product URLs from markdown links ───────
            static_md = scrape_page_markdown(app, url)
            url_map = parse_link_urls(static_md, domain="www.otto.de", product_url_regex=r'/p/')
            logger.info("Static scrape page %d: %d URLs", page_num, len(url_map))

            # ── Merge: combine JS data with URLs ────────────────────
            if not js_items and not url_map:
                logger.info("No products found on page %d — stopping.", page_num)
                break

            items = merge_products_with_urls(js_items, url_map)
            if not items:
                logger.info("No products after merge on page %d — stopping.", page_num)
                break

            new_count = 0
            name_to_idx: dict[str, int] = {}
            page_markdown = f"--- JS ---\n{js_md}\n--- STATIC ---\n{static_md}"
            for item in items:
                product = self._to_scraped_product(item, page_num)
                product.raw_markdown = page_markdown
                if product.url and product.url in seen_urls:
                    continue
                name_key = product.name[:50].lower()
                if name_key in seen_names:
                    if product.url and name_key in name_to_idx:
                        orig = all_products[name_to_idx[name_key]]
                        if not orig.url:
                            all_products[name_to_idx[name_key]] = ScrapedProduct(
                                external_id=hashlib.md5(product.url.encode()).hexdigest()[:16],
                                name=orig.name,
                                url=product.url,
                                seller_name=orig.seller_name,
                                price=orig.price,
                                currency=orig.currency,
                                rating=orig.rating,
                                review_count=orig.review_count,
                                category=orig.category,
                                rank=orig.rank,
                                rank_category=orig.rank_category,
                                extra_data=orig.extra_data,
                                raw_item=orig.raw_item,
                            )
                            seen_urls.add(product.url)
                    continue
                if product.url:
                    seen_urls.add(product.url)
                idx = len(all_products)
                seen_names.add(name_key)
                name_to_idx[name_key] = idx
                all_products.append(product)
                new_count += 1

            logger.info(
                "Page %d: %d merged products (%d new, %d total)",
                page_num, len(items), new_count, len(all_products),
            )

        return all_products

    @staticmethod
    def _build_search_url(query: str, page: int = 1) -> str:
        encoded = quote(query, safe="")
        url = f"https://www.otto.de/suche/{encoded}/"
        if page > 1:
            url += f"?p={page}"
        return url

    @staticmethod
    def _to_scraped_product(item: dict, page: int) -> ScrapedProduct:
        url = item.get("url", "")
        # Generate a stable external_id from the URL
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
            category="",
            rank=None,
            rank_category="Otto DE",
            extra_data={
                "thumbnail": "" if is_placeholder_image(item.get("image_url", "")) else item.get("image_url", ""),
                "price_old": item.get("price_old"),
                "description": item.get("description", ""),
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
registry.register(OttoScraper.SCRAPER_KEY, OttoScraper)
