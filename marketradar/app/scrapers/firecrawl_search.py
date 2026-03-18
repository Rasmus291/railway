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
    "{base}/search?query={query}",     # dm.de, some others use ?query= not ?q=
    "{base}/search?q={query}",
    "{base}/suche/?search={query}",
    "{base}/suche/{query}/",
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
                    "price": {"type": ["number", "null"], "description": "Price in EUR (numeric). Use null if price is unknown; never use 0 as placeholder."},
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

        # Determine if this platform needs JS rendering (SPA sites like dm.de)
        use_js = self._platform_needs_js_render(platform_id)
        if use_js:
            logger.info("JS rendering enabled for platform %s", platform_id)

        # Check if we already know the search URL pattern for this platform
        saved_pattern = self._load_saved_pattern(platform_id)

        search_url = None
        items = []

        if saved_pattern:
            # Use the saved pattern directly – no need to probe
            candidate_url = saved_pattern.format(base=base_url, query=quote(query, safe=""))
            logger.info("Using saved search pattern: %s", candidate_url)
            items = self._scrape_with_retry(app, candidate_url, use_js=use_js)
            if items:
                search_url = saved_pattern
            else:
                logger.warning("Saved pattern returned no products, falling back to discovery")

        # Pattern discovery: try common patterns
        if not search_url:
            for pattern in _SEARCH_PATTERNS:
                candidate_url = pattern.format(base=base_url, query=quote(query, safe=""))
                logger.info("Trying search pattern: %s", candidate_url)
                items = self._scrape_with_retry(app, candidate_url, retries=1, use_js=use_js)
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
            logger.warning("No working search pattern found for %s", base_url)
            # ── Auto-detect JS SPA — 3-level progressive rendering ────────────
            # Stage 2: waitFor only (JS-rendered but no scroll action)
            #   Same Firecrawl credit cost as full actions, but lighter — works
            #   for SPAs that don't need a scroll to load products (e.g. simple
            #   React pages that already fetch data on mount).
            # Stage 3: Full JS actions (waitFor + scroll) — triggers lazy-loading.
            #   Used only when Stage 2 also fails.
            # On first success, persist the result so future scrapes skip discovery.
            if not use_js and platform_id:
                logger.info(
                    "Static scraping found 0 products for %s — retrying with JS rendering",
                    base_url,
                )
                for pattern in _SEARCH_PATTERNS:
                    candidate_url = pattern.format(base=base_url, query=quote(query, safe=""))
                    items = self._scrape_with_retry(app, candidate_url, retries=1, use_js=True)
                    if items:
                        search_url = pattern
                        use_js = True
                        logger.info(
                            "JS retry found %d products with pattern '%s' — enabling needs_js_render",
                            len(items), pattern,
                        )
                        self._save_pattern(platform_id, pattern)
                        self._enable_js_render(platform_id)
                        break

        if not search_url:
            logger.warning("No working search pattern found for %s (tried static + JS rendering)", base_url)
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

            items = self._scrape_with_retry(app, page_url, use_js=use_js)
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

    def _scrape_with_retry(
        self,
        app,
        url: str,
        retries: int | None = None,
        use_js: bool = False,
    ) -> list[dict]:
        """Call Firecrawl extract and retry on timeout errors.

        Rendering modes:
            use_js=False  →  Static HTML fetch (1 Firecrawl credit)
            use_js=True   →  Headless browser: waitFor 3s + scroll action (~5 credits)
                             Used for JS-rendered SPAs (e.g. dm.de).
        """
        import time as _time

        max_attempts = (retries if retries is not None else self._MAX_RETRIES) + 1
        for attempt in range(1, max_attempts + 1):
            try:
                params: dict = {
                    "formats": ["markdown", "extract"],
                    "extract": {"schema": _PRODUCT_EXTRACT_SCHEMA},
                    "timeout": 60000,
                }
                if use_js:
                    # Full JS rendering: wait for async data, then scroll for lazy-loading
                    params["actions"] = [
                        {"type": "wait", "milliseconds": 3000},
                        {"type": "scroll", "direction": "down", "amount": 500},
                    ]
                result = app.scrape_url(url, params=params)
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

        price = _safe_float(item.get("price"))
        if price is not None and price <= 0:
            price = None

        return ScrapedProduct(
            external_id=ext_id,
            name=item.get("name", ""),
            url=url,
            seller_name=item.get("brand", ""),
            price=price,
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

    @staticmethod
    def _platform_needs_js_render(platform_id: int | None) -> bool:
        """Return True if the platform has needs_js_render=True in the DB."""
        if not platform_id:
            return False
        try:
            from marketradar.app.models import Platform
            val = Platform.objects.filter(pk=platform_id).values_list("needs_js_render", flat=True).first()
            return bool(val)
        except Exception:
            return False

    @staticmethod
    def _enable_js_render(platform_id: int | None) -> None:
        """Persist needs_js_render=True on the platform (auto-detection result)."""
        if not platform_id:
            return
        try:
            from marketradar.app.models import Platform
            Platform.objects.filter(pk=platform_id).update(needs_js_render=True)
            logger.info("Auto-detected SPA: set needs_js_render=True for platform %s", platform_id)
        except Exception as exc:
            logger.debug("Could not set needs_js_render: %s", exc)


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
