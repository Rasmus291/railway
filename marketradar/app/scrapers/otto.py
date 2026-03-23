from __future__ import annotations

import html
import logging
import re
from urllib.parse import quote

from django.conf import settings

from .base import BaseScraper
from .dataclasses import ScrapedProduct
from .external_id import stable_external_id
from .registry import registry
from ..shared.markdown_product_parser import (
    is_placeholder_image,
    parse_image_blocks,
    parse_link_urls,
    merge_products_with_urls,
    scrape_page_markdown,
)

logger = logging.getLogger(__name__)

_DETAIL_SELLER_MD_RE = re.compile(r"Verkäufer:\s*\n+\s*([^\n]+)", re.IGNORECASE)
_DETAIL_SELLER_HTML_RE = re.compile(
    r'class="pdp_seller__retailer-name[^"]*"[^>]*>([^<]+)<',
    re.IGNORECASE,
)
_DETAIL_RATING_MD_RE = re.compile(
    r"###\s*Kundenbewertungen[\s\S]{0,200}?([0-9]+(?:\.[0-9])?)von 5[\s\S]{0,80}?\((\d+)\)",
    re.IGNORECASE,
)
_DETAIL_IMAGE_RE = re.compile(r'https://i\.otto\.de/i/otto/[^"\'\s)]+', re.IGNORECASE)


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

    def scrape(self, query: str, enrich_details: bool = False) -> list[ScrapedProduct]:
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
                                external_id=stable_external_id(product.url, orig.name),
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

        if enrich_details and all_products:
            self._enrich_product_details(app, all_products)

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

    def _enrich_product_details(self, app, products: list[ScrapedProduct]) -> None:
        candidates = [
            p for p in products
            if p.url and (
                not (p.seller_name or "").strip()
                or p.rating is None
                or p.review_count is None
                or not (p.extra_data or {}).get("thumbnail")
            )
        ]
        logger.info("Otto detail enrichment: %d products need detail fetch", len(candidates))

        for product in candidates:
            md, detail_html = scrape_page_markdown(app, product.url, include_html=True)
            if _is_alternative_product_page(md or ""):
                logger.info("Otto detail enrichment skipped alternative page for %s", product.url)
                continue

            seller = _extract_detail_seller(md or "", detail_html or "")
            if seller:
                product.seller_name = seller

            rating, review_count = _extract_detail_rating(md or "", detail_html or "")
            if product.rating is None and rating is not None:
                product.rating = rating
            if product.review_count is None and review_count is not None:
                product.review_count = review_count

            image_url = _extract_detail_image(detail_html or "")
            if image_url:
                product.extra_data["thumbnail"] = image_url

            description = _extract_detail_description(md or "")
            if description and not (product.extra_data or {}).get("description"):
                product.extra_data["description"] = description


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


def _extract_detail_seller(markdown: str, detail_html: str) -> str:
    md_match = _DETAIL_SELLER_MD_RE.search(markdown)
    if md_match:
        return md_match.group(1).strip()

    html_match = _DETAIL_SELLER_HTML_RE.search(detail_html)
    if html_match:
        return html.unescape(html_match.group(1)).strip()

    return ""


def _extract_detail_rating(markdown: str, detail_html: str) -> tuple[float | None, int | None]:
    match = _DETAIL_RATING_MD_RE.search(markdown)
    if match:
        try:
            return float(match.group(1)), int(match.group(2))
        except (TypeError, ValueError):
            pass

    html_rating = re.search(r'Durchschnittsbewertung[:\s]*([0-9]+(?:[\.,][0-9])?)\s*von\s*5', detail_html, re.IGNORECASE)
    html_reviews = re.search(r'Anzahl Bewertungen[:\s]*([0-9]+)', detail_html, re.IGNORECASE)
    rating_value = None
    review_value = None
    if html_rating:
        try:
            rating_value = float(html_rating.group(1).replace(',', '.'))
        except (TypeError, ValueError):
            rating_value = None
    if html_reviews:
        try:
            review_value = int(html_reviews.group(1))
        except (TypeError, ValueError):
            review_value = None
    return rating_value, review_value


def _extract_detail_image(detail_html: str) -> str:
    for raw_url in _DETAIL_IMAGE_RE.findall(detail_html):
        candidate = html.unescape(raw_url).rstrip(',')
        if not is_placeholder_image(candidate):
            return candidate
    return ""


def _extract_detail_description(markdown: str) -> str:
    lines = [line.strip() for line in markdown.splitlines()]
    for idx, line in enumerate(lines):
        if line.lower() == 'verkäufer:' and idx >= 3:
            snippet = ' '.join(part for part in lines[max(0, idx - 6):idx - 1] if part)
            if snippet:
                return snippet[:500]
    return ""


def _is_alternative_product_page(markdown: str) -> bool:
    lower = markdown.lower()
    return (
        'deinen gewünschten artikel können wir leider nicht mehr liefern' in lower
        or 'hier findest du einen artikel, der dir auch gefallen könnte' in lower
    )


# Self-register
registry.register(OttoScraper.SCRAPER_KEY, OttoScraper)
