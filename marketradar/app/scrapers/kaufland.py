from __future__ import annotations

import html as html_lib
import re
import logging
from urllib.parse import quote

from .firecrawl_base import FirecrawlBaseScraper
from .registry import registry
from .dataclasses import ScrapedProduct
from .external_id import stable_external_id
from ..shared.markdown_product_parser import (
    parse_products_from_markdown,
    scrape_page_markdown,
)


logger = logging.getLogger(__name__)


_PRODUCT_HREF_RE = re.compile(
    r'href="(https://www\.kaufland\.de/product/[^"]+)"',
    re.IGNORECASE,
)
_SELLER_RE = re.compile(r'Verkäufer:\s*([^<\n\r]+)', re.IGNORECASE)
_RATING_RE = re.compile(
    r'Durchschnittsbewertung:\s*([0-9]+(?:,[0-9])?)\s*von\s*5',
    re.IGNORECASE,
)
_REVIEW_COUNT_RE = re.compile(r'Anzahl Bewertungen:\s*(\d+)', re.IGNORECASE)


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

    def scrape(self, query: str) -> list[ScrapedProduct]:
        app = self._get_firecrawl_app()
        all_products: list[ScrapedProduct] = []
        seen_urls: set[str] = set()

        for page_num in range(1, self._max_pages() + 1):
            url = self._build_search_url(query, page_num)
            logger.info("%s scrape page %d: %s", self.SCRAPER_NAME, page_num, url)

            md, html = scrape_page_markdown(app, url, include_html=True)
            if not md:
                logger.info("No markdown on page %d — stopping.", page_num)
                break

            metrics_map = _extract_kaufland_metrics_map(html or "")
            items = parse_products_from_markdown(
                md,
                domain=self.DOMAIN,
                product_url_regex=self.PRODUCT_URL_REGEX,
            )
            if not items:
                logger.info("No products on page %d — stopping.", page_num)
                break

            for item in items:
                normalized = _normalize_kaufland_url(item.get("url", ""))
                metrics = metrics_map.get(normalized, {})
                seller = metrics.get("seller")
                if seller and not item.get("seller"):
                    item["seller"] = seller
                if item.get("rating") is None and metrics.get("rating") is not None:
                    item["rating"] = metrics.get("rating")
                if item.get("review_count") is None and metrics.get("review_count") is not None:
                    item["review_count"] = metrics.get("review_count")

            new_count = 0
            for item in items:
                product = self._to_scraped_product(item, page_num)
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

    def _to_scraped_product(self, item: dict, page: int) -> ScrapedProduct:
        url = item.get("url", "")
        ext_id = stable_external_id(url, item.get("name", ""))
        seller = (
            item.get("seller")
            or item.get("brand")
            or ""
        )

        return ScrapedProduct(
            external_id=ext_id,
            name=item.get("name", ""),
            url=url,
            seller_name=seller,
            price=_safe_float(item.get("price")),
            currency="EUR",
            rating=_safe_float(item.get("rating")),
            review_count=_safe_int(item.get("review_count")),
            category=item.get("category", ""),
            rank=None,
            rank_category=self.RANK_CATEGORY or self.SCRAPER_NAME,
            extra_data={
                "thumbnail": item.get("image_url", ""),
                "price_old": item.get("price_old"),
                "source_page": page,
            },
            raw_item=item,
        )

    def _extra_data(self, item: dict) -> dict:
        return {}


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


def _normalize_kaufland_url(url: str) -> str:
    return (url or "").split("?", 1)[0].rstrip("/")


def _extract_kaufland_metrics_map(html: str) -> dict[str, dict]:
    by_url: dict[str, dict] = {}

    for match in _PRODUCT_HREF_RE.finditer(html):
        url = _normalize_kaufland_url(match.group(1) or "")
        if not url or url in by_url:
            continue

        start = max(0, match.start() - 1800)
        end = min(len(html), match.end() + 1800)
        block = html[start:end]

        seller_match = _SELLER_RE.search(block)
        rating_match = _RATING_RE.search(block)
        review_match = _REVIEW_COUNT_RE.search(block)

        seller = html_lib.unescape((seller_match.group(1) or "").strip()) if seller_match else ""
        rating = None
        if rating_match:
            try:
                rating = float(rating_match.group(1).replace(",", "."))
            except ValueError:
                rating = None

        review_count = None
        if review_match:
            try:
                review_count = int(review_match.group(1))
            except ValueError:
                review_count = None

        by_url[url] = {
            "seller": seller,
            "rating": rating,
            "review_count": review_count,
        }

    return by_url


# Self-register
registry.register(KauflandScraper.SCRAPER_KEY, KauflandScraper)
