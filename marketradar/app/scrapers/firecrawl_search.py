from __future__ import annotations

import hashlib
import logging
from urllib.parse import quote, urlparse

from django.conf import settings

from .base import BaseScraper
from .dataclasses import ScrapedProduct
from .registry import registry

logger = logging.getLogger(__name__)

# Common search URL patterns for ecommerce websites.
# {base} = website origin (e.g. https://www.dm.de)
# {query} = search keyword (URL-encoded)
_SEARCH_PATTERNS = [
    "{base}/search?q={query}",
    "{base}/suche/?search={query}",
    "{base}/suche/{query}/",
    "{base}/search?query={query}",
    "{base}/search/?q={query}",
    "{base}/catalogsearch/result/?q={query}",  # Magento
    "{base}/search?term={query}",
    "{base}/search/{query}",
]

# Extended pattern list – tried as fallback when the main list fails.
# Covers Shopware 5/6, WooCommerce, Typo3, OXID, and common German shops.
_SEARCH_PATTERNS_EXTENDED = [
    "{base}/?sSearch={query}",                     # Shopware 5
    "{base}/index.php?sSearch={query}",            # Shopware 5 alt
    "{base}/search?sSearch={query}",               # Shopware 5 alt
    "{base}/suche?sSearch={query}",                # Shopware 5 alt
    "{base}/?s={query}",                           # WooCommerce / WordPress
    "{base}/shop/?s={query}",                      # WooCommerce (with shop prefix)
    "{base}/produkte/?s={query}",                  # WooCommerce DE
    "{base}/en/search?q={query}",                  # Shopware 6 EN
    "{base}/de/search?q={query}",                  # Shopware 6 DE
    "{base}/search?keywords={query}",              # OSCommerce / ZenCart
    "{base}/suche?q={query}",                      # Generic DE
    "{base}/suche/?q={query}",                     # Generic DE alt
    "{base}/ergebnis/?q={query}",                  # Generic DE
    "{base}/nc/suche/?tx_solr%5Bq%5D={query}",    # Typo3 Solr
]

_PRODUCT_EXTRACT_SCHEMA = {
    "type": "object",
    "properties": {
        "products": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "name": {"type": "string", "description": "Full product name/title"},
                    "price": {"type": "number", "description": "Price in EUR (numeric)"},
                    "url": {"type": "string", "description": "Product detail page URL (absolute)"},
                    "brand": {"type": "string", "description": "Brand or manufacturer name"},
                    "rating": {"type": "number", "description": "Average rating (0-5 scale)"},
                    "review_count": {"type": "integer", "description": "Number of reviews"},
                    "image_url": {"type": "string", "description": "Product image URL"},
                    "description": {"type": "string", "description": "Short product description"},
                },
            },
        },
    },
}


class FirecrawlSearchScraper(BaseScraper):
    """Generic scraper for any website using Firecrawl.

    Works with any ecommerce site by auto-detecting the search URL pattern.
    The website URL is passed via the Platform's ``website_url`` field at
    scrape time (via ``target_url`` kwarg) or stored on the Platform.

    Usage:
        POST /api/scrape/
        {"platform_id": X, "query": "vitamin", "target_url": "https://www.dm.de"}

    Or if the Platform has website_url set, just:
        POST /api/scrape/
        {"platform_id": X, "query": "vitamin"}
    """

    SCRAPER_KEY = "firecrawl_search"
    SCRAPER_NAME = "Website (Firecrawl)"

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

    _MAX_RETRIES = 2

    def scrape(self, query: str, target_url: str = "", platform_id: int | None = None) -> list[ScrapedProduct]:
        if not target_url:
            raise ValueError(
                "target_url (website URL) is required. "
                "Either pass it in the request or set website_url on the Platform."
            )
        if not query:
            raise ValueError("query (search keyword) is required.")

        from firecrawl import FirecrawlApp

        api_key = getattr(settings, "FIRECRAWL_API_KEY", "")
        if not api_key:
            raise ValueError("FIRECRAWL_API_KEY is not configured in Django settings.")

        app = FirecrawlApp(api_key=api_key)
        base_url = self._normalize_base_url(target_url)

        # Check if we already know the search URL pattern for this platform
        saved_pattern = self._load_saved_pattern(platform_id)

        search_url = None
        items = []

        if saved_pattern:
            # Use the saved pattern directly – no need to probe
            candidate_url = saved_pattern.format(base=base_url, query=quote(query, safe=""))
            logger.info("Using saved search pattern: %s", candidate_url)
            items = self._scrape_with_retry(app, candidate_url)
            if items:
                search_url = saved_pattern
            else:
                logger.warning("Saved pattern returned no products, falling back to discovery")

        # Pattern discovery: try common patterns
        if not search_url:
            for pattern in _SEARCH_PATTERNS:
                candidate_url = pattern.format(base=base_url, query=quote(query, safe=""))
                logger.info("Trying search pattern: %s", candidate_url)
                items = self._scrape_with_retry(app, candidate_url, retries=1)
                if items:
                    search_url = pattern
                    logger.info("Found working pattern: %s (%d products)", pattern, len(items))
                    self._save_pattern(platform_id, pattern)
                    break

        if not search_url:
            logger.info("No working standard search pattern found for %s", base_url)
            # Extended pattern discovery if all standard patterns failed
            logger.info("Standard patterns exhausted, trying extended patterns for %s", base_url)
            for pattern in _SEARCH_PATTERNS_EXTENDED:
                candidate_url = pattern.format(base=base_url, query=quote(query, safe=""))
                logger.info("Trying extended pattern: %s", candidate_url)
                items = self._scrape_with_retry(app, candidate_url, retries=1)
                if items:
                    search_url = pattern
                    logger.info("Found working extended pattern: %s (%d products)", pattern, len(items))
                    self._save_pattern(platform_id, pattern)
                    break

        if not search_url:
            logger.warning(
                "No working search URL found for %s with keyword '%s'. "
                "The website may use a custom search structure. "
                "Set 'search_url_pattern' manually on the Platform if you know the correct URL.",
                base_url, query,
            )
            return []

        # First page already fetched above
        all_products: list[ScrapedProduct] = []
        seen_urls: set[str] = set()
        domain = urlparse(base_url).netloc

        for item in items:
            product = self._to_scraped_product(item, 1, domain)
            if product.url and product.url in seen_urls:
                continue
            if product.url:
                seen_urls.add(product.url)
            all_products.append(product)

        logger.info("Page 1: %d products", len(all_products))

        # Fetch remaining pages
        max_pages = self._max_pages()
        for page_num in range(2, max_pages + 1):
            page_url = self._add_page_param(
                search_url.format(base=base_url, query=quote(query, safe="")),
                page_num,
            )
            logger.info("Scraping page %d: %s", page_num, page_url)

            items = self._scrape_with_retry(app, page_url)
            if not items:
                break

            new_count = 0
            for item in items:
                product = self._to_scraped_product(item, page_num, domain)
                if product.url and product.url in seen_urls:
                    continue
                if product.url:
                    seen_urls.add(product.url)
                all_products.append(product)
                new_count += 1

            logger.info("Page %d: %d new products (total: %d)", page_num, new_count, len(all_products))

        return all_products

    @staticmethod
    def _normalize_base_url(url: str) -> str:
        parsed = urlparse(url)
        if not parsed.scheme:
            url = "https://" + url
            parsed = urlparse(url)
        return f"{parsed.scheme}://{parsed.netloc}"

    @staticmethod
    def _add_page_param(url: str, page: int) -> str:
        sep = "&" if "?" in url else "?"
        return f"{url}{sep}page={page}"

    def _scrape_with_retry(self, app, url: str, retries: int | None = None) -> list[dict]:
        """Call Firecrawl extract and retry on timeout errors."""
        import time as _time

        max_attempts = (retries if retries is not None else self._MAX_RETRIES) + 1
        for attempt in range(1, max_attempts + 1):
            try:
                result = app.scrape_url(url, params={
                    "formats": ["markdown", "extract"],
                    "extract": {"schema": _PRODUCT_EXTRACT_SCHEMA},
                    "timeout": 60000,
                })
                return self._parse_extract_result(result)
            except Exception as exc:
                is_timeout = "timeout" in str(exc).lower()
                if is_timeout and attempt < max_attempts:
                    logger.info("Attempt %d/%d timed out for %s, retrying…", attempt, max_attempts, url)
                    _time.sleep(2)
                    continue
                logger.debug("Scrape failed for %s (attempt %d): %s", url, attempt, exc)
                return []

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
    def _to_scraped_product(item: dict, page: int, domain: str) -> ScrapedProduct:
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
            category="",
            rank=None,
            rank_category=domain,
            extra_data={
                "thumbnail": item.get("image_url", ""),
                "description": item.get("description", ""),
                "source_page": page,
            },
            raw_item=item,
        )

    @staticmethod
    def _load_saved_pattern(platform_id: int | None) -> str:
        """Return the stored search_url_pattern for a platform, or ''."""
        if not platform_id:
            return ""
        try:
            from marketradar.app.models import Platform
            plat = Platform.objects.filter(pk=platform_id).values_list("search_url_pattern", flat=True).first()
            return plat or ""
        except Exception:
            return ""

    @staticmethod
    def _save_pattern(platform_id: int | None, pattern: str) -> None:
        """Persist a working search_url_pattern on the platform."""
        if not platform_id:
            return
        try:
            from marketradar.app.models import Platform
            Platform.objects.filter(pk=platform_id).update(search_url_pattern=pattern)
            logger.info("Saved search pattern '%s' for platform %s", pattern, platform_id)
        except Exception as exc:
            logger.debug("Could not save pattern: %s", exc)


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
registry.register(FirecrawlSearchScraper.SCRAPER_KEY, FirecrawlSearchScraper)
