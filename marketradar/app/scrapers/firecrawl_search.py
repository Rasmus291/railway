from __future__ import annotations

import logging
import re
from urllib.parse import quote, urlparse

from django.conf import settings

from .base import BaseScraper
from .external_id import stable_external_id
from .dataclasses import ScrapedProduct
from .registry import registry
from ..relevance import score_product
from ..shared.markdown_product_parser import (
    parse_products_from_markdown,
    scrape_page_markdown,
)

logger = logging.getLogger(__name__)

_TEMU_NAME_BLOCKLIST = (
    "lightning deals",
    "best-selling items",
    "local warehouse",
    "top pick local",
    "5-star rated",
    "limited time offer",
)

# Words in product names that indicate the item is NOT a consumable supplement
# (Temu result will be excluded regardless of relevance score)
_TEMU_PRODUCT_BLOCKLIST = (
    # Animals / pets
    " horse", "equine", " pferd", " horses",
    " for horses", " for dogs", " for cats", " for pets",
    " hunde", " katzen",
    # Non-consumable educational / decorative items
    " chart", " charts", " poster", " infographic",
    " wall chart", " nutrition chart", " vitamin chart",
    " guide book", " reference card",
    # Beauty / cosmetic (not competitive supplement products)
    " hair oil", " haaröl", " serum", " facial",
    " skincare", " skin care", " cosmetic", " shampoo",
)

_TEMU_SUPPLEMENT_SIGNALS = (
    "vitamin", "multivitamin", "mineral", "micronutrient", "mikronährstoff",
    "supplement", "nahrungserg", "nutrient", "nutrition", "konzentrat",
    "concentrate", "liquid", "drops", "tonic", "tonikum", "drink",
    "capsule", "kapsel", "kapseln",
)

_TEMU_KNOWN_BRAND_QUERIES: frozenset[str] = frozenset({
    "lavita", "la vita", "orthomol", "juice plus", "fitline", "cellagon",
    "regulatpro", "lebenskraftpur", "sunday natural", "dr. wolz", "feel natural",
    "doppelherz", "nature love", "gloryfeel", "taxofit", "salus",
    "rabenhorst", "naturtreu",
})

# Minimum relevance score required to keep a Temu product from the fallback.
_TEMU_FALLBACK_MIN_SCORE = 2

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
        domain = urlparse(base_url).netloc

        # Determine if this platform needs JS rendering (SPA sites like dm.de)
        use_js = self._platform_needs_js_render(platform_id)
        if use_js:
            logger.info("JS rendering enabled for platform %s", platform_id)

        # Check if we already know the search URL pattern for this platform
        saved_pattern = self._load_saved_pattern(platform_id)

        search_url = None
        items = []
        is_temu = self._is_temu_domain(domain)

        if is_temu:
            fallback_items = self._scrape_temu_google_fallback(query)
            if fallback_items:
                logger.info(
                    "Temu fallback produced %d keyword-matching candidates for '%s'",
                    len(fallback_items), query,
                )
                return [
                    self._to_scraped_product(item, 1, domain)
                    for item in fallback_items
                ]
            logger.info("Temu fallback found no relevant keyword-matching products for '%s'", query)
            return []

        if saved_pattern:
            # Use the saved pattern directly – no need to probe
            candidate_url = saved_pattern.format(base=base_url, query=quote(query, safe=""))
            logger.info("Using saved search pattern: %s", candidate_url)
            items = self._scrape_with_retry(app, candidate_url, use_js=use_js, domain=domain)
            if is_temu:
                items = self._filter_temu_items(items, query=query)
            if items:
                search_url = saved_pattern
            else:
                logger.warning("Saved pattern returned no products, falling back to discovery")

        # Pattern discovery: try common patterns
        if not search_url:
            for pattern in _SEARCH_PATTERNS:
                candidate_url = pattern.format(base=base_url, query=quote(query, safe=""))
                logger.info("Trying search pattern: %s", candidate_url)
                items = self._scrape_with_retry(app, candidate_url, retries=1, use_js=use_js, domain=domain)
                if is_temu:
                    items = self._filter_temu_items(items, query=query)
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
                items = self._scrape_with_retry(app, candidate_url, retries=1, domain=domain)
                if is_temu:
                    items = self._filter_temu_items(items, query=query)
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
            if not use_js and platform_id:
                logger.info(
                    "Static scraping found 0 products for %s — retrying with JS rendering",
                    base_url,
                )
                for pattern in _SEARCH_PATTERNS:
                    candidate_url = pattern.format(base=base_url, query=quote(query, safe=""))
                    items = self._scrape_with_retry(app, candidate_url, retries=1, use_js=True, domain=domain)
                    if is_temu:
                        items = self._filter_temu_items(items, query=query)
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
        rank_counter = 0

        for item in items:
            rank_counter += 1
            product = self._to_scraped_product(item, 1, domain, rank=rank_counter)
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

            items = self._scrape_with_retry(app, page_url, use_js=use_js, domain=domain)
            if is_temu:
                items = self._filter_temu_items(items, query=query)
            if not items:
                break

            new_count = 0
            for item in items:
                rank_counter += 1
                product = self._to_scraped_product(item, page_num, domain, rank=rank_counter)
                if product.url and product.url in seen_urls:
                    continue
                if product.url:
                    seen_urls.add(product.url)
                all_products.append(product)
                new_count += 1

            logger.info("Page %d: %d new products (total: %d)", page_num, new_count, len(all_products))

        return all_products

    @staticmethod
    def _is_temu_domain(domain: str) -> bool:
        return "temu.com" in (domain or "").lower()

    @staticmethod
    def _is_temu_product_url(url: str) -> bool:
        if not url:
            return False
        lowered = url.lower().strip()
        if "temu.com" not in lowered:
            return False

        parsed = urlparse(lowered)
        path = parsed.path or ""

        # Exclude obvious non-product pages.
        if any(s in path for s in ("/search", "/search_result", "/category", "/collections", "/mall")):
            return False

        # Product URL markers commonly used on Temu product detail pages.
        if "-g-" in path:
            return True
        if path.endswith("goods.html"):
            return True
        if re.search(r"g-\d+", path):
            return True
        return False

    @classmethod
    def _filter_temu_items(cls, items: list[dict], query: str = "") -> list[dict]:
        if not items:
            return []

        filtered: list[dict] = []
        dropped_count = 0

        for item in items:
            name = str(item.get("name") or "").strip()
            url = str(item.get("url") or "").strip()
            price = _safe_float(item.get("price"))
            name_lower = name.lower()

            # 1) Required fields filter
            if not name or not url or price is None or price <= 0:
                dropped_count += 1
                continue

            # 2) Name blocklist filter
            if any(blocked in name_lower for blocked in _TEMU_NAME_BLOCKLIST):
                dropped_count += 1
                continue

            # 3) URL hardfilter (Temu product detail URLs only)
            if not cls._is_temu_product_url(url):
                dropped_count += 1
                continue

            # 4) Only keep LaVita-relevant, keyword-aligned products.
            description = str(item.get("description") or "").strip()
            if query and not cls._is_temu_relevant_match(name, description, query):
                dropped_count += 1
                continue

            filtered.append(item)

        if dropped_count:
            logger.info("Temu filter removed %d/%d raw items", dropped_count, len(items))

        return filtered

    def _scrape_temu_google_fallback(self, query: str) -> list[dict]:
        """Fallback for Temu when Firecrawl returns only anti-bot / category markup.

        Strategy:
        1. Primary Google search: ``{original query} temu``.
        2. If fewer than ``_TEMU_FALLBACK_MIN_RESULTS`` product pages found, also
           run English supplement fallback queries to discover relevant Temu
           products whose titles are in English / Chinese (most Temu titles are).
        3. Accept any Temu product URL with relevance score ≥ _TEMU_FALLBACK_MIN_SCORE.
        """
        try:
            from serpapi import GoogleSearch  # type: ignore[import-untyped]
        except ImportError:
            logger.warning("Temu fallback unavailable: serpapi package is missing")
            return []

        api_key = getattr(settings, "SERPAPI_KEY", "")
        if not api_key:
            logger.warning("Temu fallback unavailable: SERPAPI_KEY is not configured")
            return []

        seen_urls: set[str] = set()
        items: list[dict] = []

        # Build list of Google queries to run.
        # 1) Always try primary query first.
        # 2) For generic keywords, always add English supplement fallback.
        # 3) For brand queries, add fallback only if primary returns no products.
        primary_q = self._build_temu_primary_query(query)
        fallback_q = self._build_temu_english_supplement_query(query)
        is_brand_query = self._is_temu_brand_query(query)
        queries_to_try: list[str] = [primary_q]
        if not is_brand_query:
            queries_to_try.append(fallback_q)

        for gq in queries_to_try:
            try:
                result = GoogleSearch({
                    "engine": "google",
                    "q": gq,
                    "gl": "de",
                    "hl": "de",
                    "num": 20,
                    "api_key": api_key,
                }).get_dict()
            except Exception as exc:
                logger.warning("Temu Google fallback query '%s' failed: %s", gq, exc)
                continue

            logger.info("Temu fallback Google query '%s': %d organic results", gq,
                        len(result.get("organic_results", [])))

            for row in result.get("organic_results", []):
                url = str(row.get("link") or "").strip()
                name = str(row.get("title") or "").strip()
                description = str(row.get("snippet") or "").strip()

                if not url or url in seen_urls:
                    continue
                if not self._is_temu_product_url(url):
                    continue
                if not self._is_temu_relevant(name, description):
                    continue

                # Deduplicate by normalised product name to avoid showing the same
                # product from different country-specific Temu subdomains.
                name_key = _normalise_temu_name(name)
                if name_key and any(
                    _normalise_temu_name(existing["name"]) == name_key for existing in items
                ):
                    seen_urls.add(url)
                    continue

                seen_urls.add(url)
                items.append({
                    "name": name,
                    "url": url,
                    "description": description,
                    "image_url": row.get("thumbnail", ""),
                })

        if is_brand_query and not items:
            try:
                result = GoogleSearch({
                    "engine": "google",
                    "q": fallback_q,
                    "gl": "de",
                    "hl": "de",
                    "num": 20,
                    "api_key": api_key,
                }).get_dict()
                logger.info(
                    "Temu brand fallback query '%s': %d organic results",
                    fallback_q, len(result.get("organic_results", [])),
                )
                for row in result.get("organic_results", []):
                    url = str(row.get("link") or "").strip()
                    name = str(row.get("title") or "").strip()
                    description = str(row.get("snippet") or "").strip()

                    if not url or url in seen_urls:
                        continue
                    if not self._is_temu_product_url(url):
                        continue
                    if not self._is_temu_relevant(name, description):
                        continue

                    name_key = _normalise_temu_name(name)
                    if name_key and any(
                        _normalise_temu_name(existing["name"]) == name_key for existing in items
                    ):
                        seen_urls.add(url)
                        continue

                    seen_urls.add(url)
                    items.append({
                        "name": name,
                        "url": url,
                        "description": description,
                        "image_url": row.get("thumbnail", ""),
                    })
            except Exception as exc:
                logger.warning("Temu brand fallback query '%s' failed: %s", fallback_q, exc)

        logger.info("Temu fallback: %d relevant products found for '%s'", len(items), query)
        return items

    @staticmethod
    def _is_temu_brand_query(query: str) -> bool:
        """Return True if the query targets a specific brand (not a generic keyword)."""
        q_lower = (query or "").lower()
        return any(brand in q_lower for brand in _TEMU_KNOWN_BRAND_QUERIES)

    @staticmethod
    def _build_temu_primary_query(query: str) -> str:
        query = (query or "").strip()
        if not query:
            return "temu"
        if "temu" in query.lower():
            return query
        return f"{query} temu"

    @staticmethod
    def _build_temu_english_supplement_query(query: str) -> str:
        """Return an English supplement query targeting Temu products.

        Temu products mostly have English titles. This query broadens discovery
        so that relevant products surface even when the German keyword isn't
        indexed by Google on Temu.
        """
        q_lower = (query or "").lower()
        if any(kw in q_lower for kw in ("flüssig", "liquid", "fluessig", "drink")):
            return "liquid vitamin supplement multivitamin concentrate temu site:temu.com"
        if any(kw in q_lower for kw in ("konzentrat", "concentrate", "vitalstoff", "mikronährstoff")):
            return "micronutrient vitamin mineral supplement liquid temu site:temu.com"
        if "multivitamin" in q_lower:
            return "liquid multivitamin mineral supplement temu site:temu.com"
        # Generic supplement fallback
        return "vitamin mineral supplement liquid drops temu site:temu.com"

    @classmethod
    def _is_temu_relevant(cls, name: str, description: str) -> bool:
        """Return True if a Temu product is relevant to the LaVita competitive space.

        Criteria:
        * Relevance score >= _TEMU_FALLBACK_MIN_SCORE (currently 2).
        * Not a clearly non-relevant product (animal, clothing, hardware).
        """
        text = f"{name} {description}".strip()
        if not text:
            return False
        relevance_score = score_product(name, "", description)
        if relevance_score < _TEMU_FALLBACK_MIN_SCORE:
            return False
        # Exclude animal / pet products even if the relevance score is high
        text_lower = text.lower()
        if any(blocked in text_lower for blocked in _TEMU_PRODUCT_BLOCKLIST):
            return False
        if not any(signal in text_lower for signal in _TEMU_SUPPLEMENT_SIGNALS):
            return False
        return True

    # Legacy alias kept for back-compat with existing callers (internal only)
    @classmethod
    def _is_temu_relevant_match(cls, name: str, description: str, query: str) -> bool:
        return cls._is_temu_relevant(name, description)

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
        domain: str = "",
    ) -> list[dict]:
        """Scrape page markdown and parse products, with retry on timeout.

        Rendering modes:
            use_js=False  →  Static HTML fetch (1 Firecrawl credit)
            use_js=True   →  Headless browser: waitFor 3s + scroll (~5 credits)
        """
        import time as _time

        max_attempts = (retries if retries is not None else self._MAX_RETRIES) + 1
        for attempt in range(1, max_attempts + 1):
            actions = None
            if use_js:
                actions = [
                    {"type": "wait", "milliseconds": 3000},
                    {"type": "scroll", "direction": "down", "amount": 500},
                ]
            result = scrape_page_markdown(
                app, url, actions=actions, include_html=True,
            )
            md, html = result if isinstance(result, tuple) else (result, '')
            if md:
                return parse_products_from_markdown(
                    md, domain=domain, html=html,
                )

            # scrape_page_markdown logs warnings internally;
            # retry only on empty result when retries remain
            if attempt < max_attempts:
                logger.info("Attempt %d/%d returned empty for %s, retrying…", attempt, max_attempts, url)
                _time.sleep(2)
                continue
            return []
        return []

    @staticmethod
    def _to_scraped_product(item: dict, page: int, domain: str, rank: int | None = None) -> ScrapedProduct:
        url = item.get("url", "")
        ext_id = stable_external_id(url, item.get("name", ""))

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
            rank=rank,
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


def _normalise_temu_name(name: str) -> str:
    """Return a compact lowercase name for Temu product deduplication."""
    return re.sub(r"[^a-z0-9]", "", (name or "").lower())[:60]


# Self-register
registry.register(FirecrawlSearchScraper.SCRAPER_KEY, FirecrawlSearchScraper)
