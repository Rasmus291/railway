from __future__ import annotations

import logging
import re
from urllib.parse import quote

from .dataclasses import ScrapedProduct
from .external_id import stable_external_id
from .firecrawl_base import FirecrawlBaseScraper, _safe_float, _safe_int
from .registry import registry
from ..shared.markdown_product_parser import (
    parse_products_from_markdown,
    scrape_page_markdown,
)

logger = logging.getLogger(__name__)

# Regex to extract PZN / article number from a Shop Apotheke product URL.
# Example: /arzneimittel/18412996/ibuprofen-400-mg-filmtabletten.htm → 18412996
_PZN_RE = re.compile(r'/(\d{6,10})/')

# Price on a product detail page: first "€ X,XX" or "X,XX €" with value > 0.50
_PRICE_RE = re.compile(r'€\s*(\d+[.,]\d{2})|(\d+[.,]\d{2})\s*€')
_OLD_PRICE_RE = re.compile(r'(?:AVP|UVP)\s*(?:/\s*UVP)?\s*\d?\s*€\s*(\d+[.,]\d{2})')
_RATING_RE = re.compile(r'(\d(?:[.,]\d)?)\s*(?:von|/)\s*5')
_REVIEW_RE = re.compile(r'(\d+)\s*Kundenbewertungen?')


def _product_name_from_url(url: str) -> str:
    """Extract a human-readable product name from its URL slug.

    Example: .../ibuprofen-400-mg-filmtabletten.htm → Ibuprofen 400 Mg Filmtabletten
    """
    slug = url.rstrip('/').split('/')[-1]
    slug = re.sub(r'\.htm[l]?$', '', slug)
    return slug.replace('-', ' ').title()


def _pzn_from_url(url: str) -> str:
    """Extract the PZN / article number from a product URL."""
    m = _PZN_RE.search(url)
    return m.group(1) if m else ''


def _thumbnail_from_pzn(pzn: str) -> str:
    """Construct CDN image URL from a PZN number.

    Pattern: PZN ``18412996`` →
    ``https://cdn.shop-apotheke.com/images/D18/412/996/D18412996-p1.jpg``
    Only works reliably for 8-digit PZNs.
    """
    if not pzn or not pzn.isdigit() or len(pzn) < 7:
        return ''
    padded = pzn.zfill(8)
    return (
        f"https://cdn.shop-apotheke.com/images/"
        f"D{padded[:2]}/{padded[2:5]}/{padded[5:8]}/"
        f"D{padded}-p1.jpg"
    )


def _is_product_url(url: str) -> bool:
    """Check if a URL is a Shop Apotheke product page (not a category/PDF)."""
    if 'cdn.' in url or '.pdf' in url:
        return False
    if '/search' in url:
        return False
    # Must end with .htm and contain a numeric article ID
    return '.htm' in url and bool(_PZN_RE.search(url))


class ShopApothekeScraper(FirecrawlBaseScraper):
    """Scrape shop-apotheke.com products via Wirkstoff pages + Firecrawl Map.

    Shop Apotheke blocks search/category pages for bots (returns 404).
    This scraper uses a multi-phase approach:

    1. **Wirkstoff page** (``/wirkstoff-{query}``) — a listing page that
       is *not* blocked and returns products with prices, ratings, and
       review counts on a single page.
    1b. **Search page** (``/search?q={query}``) — fallback when no
       Wirkstoff page exists.  Scraped with JS rendering via Firecrawl.
    2. **Firecrawl Map** (fallback) — discovers additional product URLs
       by searching the site's sitemap.  Products from the Map only have
       name, URL, PZN, and a constructed thumbnail.

    Optionally, ``enrich_details=True`` scrapes individual product pages
    for detailed price/rating data for products found via Map.
    """

    SCRAPER_KEY = "shop_apotheke"
    SCRAPER_NAME = "Shop Apotheke"
    DOMAIN = "www.shop-apotheke.com"
    RANK_CATEGORY = "Shop Apotheke"

    # JS actions for Wirkstoff page rendering
    _JS_ACTIONS = [
        {"type": "wait", "milliseconds": 3000},
        {"type": "scroll", "direction": "down", "amount": 3000},
        {"type": "wait", "milliseconds": 1500},
        {"type": "scroll", "direction": "down", "amount": 3000},
        {"type": "wait", "milliseconds": 1500},
    ]

    @staticmethod
    def _build_search_url(query: str, page: int = 1) -> str:
        return f"https://www.shop-apotheke.com/search?q={quote(query, safe='')}"

    def scrape(self, query: str, enrich_details: bool = False, platform_id: int | None = None) -> list[ScrapedProduct]:
        app = self._get_firecrawl_app()
        all_products: list[ScrapedProduct] = []
        seen_urls: set[str] = set()

        # Phase 1: Try Wirkstoff page (has prices, ratings, names)
        wirkstoff_products = self._scrape_wirkstoff_page(app, query)
        for rank, item in enumerate(wirkstoff_products, start=1):
            url = item.get('url', '')
            if url in seen_urls:
                continue
            seen_urls.add(url)

            pzn = _pzn_from_url(url)
            image_url = item.get('image_url') or _thumbnail_from_pzn(pzn)
            ext_id = stable_external_id(url, item.get('name', ''))

            product = ScrapedProduct(
                external_id=ext_id,
                name=item.get('name', ''),
                url=url,
                seller_name='Shop Apotheke',
                price=_safe_float(item.get('price')),
                currency='EUR',
                rating=_safe_float(item.get('rating')),
                review_count=_safe_int(item.get('review_count')),
                category='',
                rank=rank,
                rank_category=self.RANK_CATEGORY,
                extra_data={
                    'thumbnail': image_url,
                    'price_old': item.get('price_old'),
                    'pzn': pzn,
                    'source_page': 1,
                    'source': 'wirkstoff',
                },
                raw_item=item,
            )
            all_products.append(product)

        logger.info(
            "%s: Wirkstoff page found %d products for '%s'",
            self.SCRAPER_NAME, len(all_products), query,
        )

        # Phase 2: Firecrawl Map for additional products
        map_products = self._discover_via_map(app, query)

        # Filter map URLs to only unseen ones
        new_map_urls = [u for u in map_products if u not in seen_urls]
        for u in new_map_urls:
            seen_urls.add(u)

        # Enrich ALL map products with detail page data (price, rating, etc.)
        # Always scrape detail pages to get up-to-date ratings and prices.
        enrich_map = enrich_details or not all_products
        detail_data: dict[str, dict] = {}

        # Batch-enrich detail pages (parallel, much faster)
        if enrich_map and new_map_urls:
            detail_data = self._batch_scrape_details(app, new_map_urls)

        next_rank = len(all_products) + 1
        for url in new_map_urls:
            name = _product_name_from_url(url)
            pzn = _pzn_from_url(url)
            ext_id = stable_external_id(url, name)
            image_url = _thumbnail_from_pzn(pzn)

            dd = detail_data.get(url, {})
            price = dd.get('price')
            price_old = dd.get('price_old')
            rating = dd.get('rating')
            review_count = dd.get('review_count')
            raw_md = dd.get('raw_md', '')
            if dd.get('image_url'):
                image_url = dd['image_url']

            product = ScrapedProduct(
                external_id=ext_id,
                name=name,
                url=url,
                seller_name='Shop Apotheke',
                price=price,
                currency='EUR',
                rating=rating,
                review_count=review_count,
                category='',
                rank=next_rank,
                rank_category=self.RANK_CATEGORY,
                extra_data={
                    'thumbnail': image_url,
                    'price_old': price_old,
                    'pzn': pzn,
                    'source_page': 1,
                    'source': 'map',
                    'description': dd.get('description', ''),
                    'ingredients': dd.get('ingredients', ''),
                    'nutrients': dd.get('nutrients', {}),
                },
                raw_item={'url': url, 'name': name, 'pzn': pzn},
            )
            product.raw_markdown = raw_md
            all_products.append(product)
            next_rank += 1

        logger.info(
            "%s: total %d products for '%s' (Wirkstoff + Map)",
            self.SCRAPER_NAME, len(all_products), query,
        )
        return all_products

    # ── Wirkstoff page scraping ──────────────────────────────────────

    def _scrape_wirkstoff_page(self, app, query: str) -> list[dict]:
        """Scrape the Wirkstoff listing page for the given query.

        URL: ``https://www.shop-apotheke.com/wirkstoff-{query}``

        First tries a lightweight scrape (1 credit) to check if the page
        exists.  Only if it does, a full JS-rendered scrape (5 credits) is
        made to load all product data.

        Returns a list of product dicts with name, url, price, rating, etc.
        """
        slug = quote(query.lower().replace(' ', '-'), safe='-')
        url = f"https://www.shop-apotheke.com/wirkstoff-{slug}"
        logger.info("%s: checking Wirkstoff page: %s", self.SCRAPER_NAME, url)

        # Quick check without JS (1 credit instead of 5)
        md = scrape_page_markdown(app, url)
        if not md or 'Entschuldigung' in md[:500]:
            logger.info("Wirkstoff page not available for '%s'", query)
            return []

        # Page exists — scrape again with JS for full product data
        logger.info("%s: Wirkstoff page exists, scraping with JS: %s", self.SCRAPER_NAME, url)
        md = scrape_page_markdown(app, url, actions=self._JS_ACTIONS)
        if not md:
            return []

        items = parse_products_from_markdown(
            md, domain=self.DOMAIN,
            product_url_regex=r'/\d+/[^/]+\.htm',
        )
        logger.info("Wirkstoff page: %d products parsed", len(items))
        return items

    # ── Firecrawl Map discovery ──────────────────────────────────────

    def _discover_via_map(self, app, query: str) -> list[str]:
        """Use Firecrawl Map to discover product page URLs."""
        max_pages = self._max_pages()
        max_results = max(50, max_pages * 30)
        max_results = min(max_results, 200)

        logger.info(
            "%s: Firecrawl Map for '%s' (limit=%d)",
            self.SCRAPER_NAME, query, max_results,
        )

        try:
            map_result = app.map_url('https://www.shop-apotheke.com/', params={
                'search': query,
                'limit': max_results,
            })
        except Exception as exc:
            logger.error("Firecrawl Map failed: %s", exc)
            return []

        if isinstance(map_result, dict):
            urls = map_result.get('links', [])
        elif isinstance(map_result, list):
            urls = map_result
        else:
            urls = getattr(map_result, 'links', None) or []

        product_urls = [u for u in urls if isinstance(u, str) and _is_product_url(u)]
        logger.info(
            "%s: Map returned %d URLs, %d are product pages",
            self.SCRAPER_NAME, len(urls), len(product_urls),
        )
        return product_urls

    # ── Batch detail scraping ────────────────────────────────────────

    def _batch_scrape_details(self, app, urls: list[str]) -> dict[str, dict]:
        """Batch-scrape product detail pages using Firecrawl's batch API.

        Returns a dict mapping URL → {price, price_old, rating, review_count, image_url, raw_md}.
        Same credits as sequential scraping, but ~5-10× faster.
        """
        logger.info(
            "%s: batch-scraping %d detail pages",
            self.SCRAPER_NAME, len(urls),
        )
        try:
            batch_result = app.batch_scrape_urls(
                urls,
                params={'formats': ['markdown']},
            )
        except Exception as exc:
            logger.error("Batch scrape failed: %s — falling back to sequential", exc)
            # Fallback to sequential scraping
            result = {}
            for url in urls:
                data = self._scrape_product_detail(app, url)
                price, price_old, rating, review_count, image_url, raw_md = data
                result[url] = {
                    'price': price, 'price_old': price_old,
                    'rating': rating, 'review_count': review_count,
                    'image_url': image_url, 'raw_md': raw_md,
                }
            return result

        # Parse batch results
        result: dict[str, dict] = {}
        data_list = []
        if isinstance(batch_result, dict):
            data_list = batch_result.get('data', [])
        elif isinstance(batch_result, list):
            data_list = batch_result
        else:
            data_list = getattr(batch_result, 'data', []) or []

        for item in data_list:
            if isinstance(item, dict):
                url = item.get('metadata', {}).get('sourceURL', '')
                md = item.get('markdown', '')
            else:
                url = getattr(getattr(item, 'metadata', None), 'sourceURL', '') or ''
                md = getattr(item, 'markdown', '') or ''

            if not url or not md:
                continue

            parsed = self._parse_detail_markdown(md)
            parsed['raw_md'] = md
            result[url] = parsed

        logger.info(
            "%s: batch scrape got %d/%d results",
            self.SCRAPER_NAME, len(result), len(urls),
        )
        return result

    @staticmethod
    def _parse_detail_markdown(md: str) -> dict:
        """Extract price, rating, review_count, image_url, description, and ingredients from detail page markdown."""
        # Price: first € value > 0.50
        price = None
        for pm in _PRICE_RE.finditer(md):
            val_str = pm.group(1) or pm.group(2)
            val = float(val_str.replace(',', '.'))
            if val > 0.50:
                price = val
                break

        # Old price (UVP/AVP)
        price_old = None
        opm = _OLD_PRICE_RE.search(md)
        if opm:
            price_old = float(opm.group(1).replace(',', '.'))

        # Rating
        rating = None
        rm = _RATING_RE.search(md)
        if rm:
            rating = float(rm.group(1).replace(',', '.'))

        # Review count
        review_count = None
        rcm = _REVIEW_RE.search(md)
        if rcm:
            review_count = int(rcm.group(1))

        # Product image
        image_url = ''
        img_m = re.search(r'!\[[^\]]*\]\((https://cdn\.shop-apotheke\.com/[^)]+)\)', md)
        if img_m:
            image_url = img_m.group(1)

        # Description (first substantial paragraph, skip banners)
        description = ''
        for line in md.split('\n'):
            stripped = line.strip()
            if (len(stripped) > 80
                    and not stripped.startswith(('|', '#', '!', '[', '-'))
                    and 'E-Rezept' not in stripped
                    and 'Rabatt' not in stripped[:30]
                    and 'cookie' not in stripped.lower()[:30]):
                description = stripped[:500]
                break

        # Ingredients (Zutaten section)
        ingredients = ''
        zutaten_m = re.search(
            r'\*\*Zutaten:?\*\*\s*\n?(.*?)(?:\n\n|\n\*\*|\n#|\n\|)',
            md, re.DOTALL,
        )
        if zutaten_m:
            ingredients = zutaten_m.group(1).strip()[:1000]

        # Nutrients table (markdown table rows with vitamin/mineral amounts)
        nutrients = {}
        for row_m in re.finditer(
            r'\|\s*(.+?)\s*\|\s*(\d+(?:[.,]\d+)?\s*(?:mg|µg|g|IE|kcal|kJ|ml|a-TE)\b[^|]*?)\s*\|',
            md,
        ):
            name = row_m.group(1).strip().strip('*')
            amount = row_m.group(2).strip()
            if name and not name.startswith('--') and len(name) > 1:
                nutrients[name] = amount

        return {
            'price': price, 'price_old': price_old,
            'rating': rating, 'review_count': review_count,
            'image_url': image_url,
            'description': description,
            'ingredients': ingredients,
            'nutrients': nutrients,
        }

    def _extra_data(self, item: dict) -> dict:
        return {
            "pzn": item.get("pzn", ""),
            "package_size": item.get("package_size", ""),
        }


# Self-register
registry.register(ShopApothekeScraper.SCRAPER_KEY, ShopApothekeScraper)
