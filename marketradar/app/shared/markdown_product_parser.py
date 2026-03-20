"""Generic markdown product parser for Firecrawl-based scrapers.

Replaces Firecrawl's LLM-based ``extract`` mode with direct regex parsing
of the markdown output.  This avoids the LLM context-window limitation
that causes incomplete extraction (only 4-14 of potentially 100+ products).

Three parsing modes:

1. **Link-based** – ``[name](url)`` + nearby price/rating data
2. **Image-block** – ``![name](img_url)`` + nearby data (JS-rendered pages)
3. **Dual-mode** – JS scrape (images + prices) + static scrape (URLs) + merge
"""

from __future__ import annotations

import logging
import re
from urllib.parse import urlparse

logger = logging.getLogger(__name__)

# ── Price patterns ───────────────────────────────────────────────────
# &nbsp; is used by some shops (e.g. dm.de) between the number and €
_PRICE_RE = re.compile(r'(?:ab\s+)?(\d+[.,]\d{2})(?:&nbsp;|\s)*€|€(?:&nbsp;|\s)*(\d+[.,]\d{2})')
_OLD_PRICE_RE = re.compile(
    r'(?:UVP|statt|vorher|ehem\.?)\s*:?\s*(\d+[.,]\d{2})(?:&nbsp;|\s)*€',
    re.IGNORECASE,
)
# Fallback for shops that embed price in aria/sr-only text as "Preis: X,XX"
# (used by dm.de, possibly others) — works even without the € symbol
_ARIA_PRICE_RE = re.compile(r'[Pp]reis:\s*(\d+[.,]\d{2})')

# ── Rating / review patterns ────────────────────────────────────────
_RATING_RE = re.compile(
    r'(?<!\d)(\d(?:[.,]\d)?)\s*/\s*5(?!\d)'
    r'|(?<!\d)(\d(?:[.,]\d)?)\s*(?:von|out of)\s*5(?!\d)'
    r'|★\s*(\d(?:[.,]\d)?)',
    re.IGNORECASE,
)
_REVIEW_COUNT_RE = re.compile(
    r'\((\d+)\s*(?:Bewertungen?|Reviews?|Rezensionen?)?\)',
    re.IGNORECASE,
)
_PAREN_NUMBER_RE = re.compile(r'^\((\d+)\)$')

# ── Markdown element patterns ───────────────────────────────────────
_LINK_RE = re.compile(r'\[([^\]]+)\]\(([^)]+)\)')
_IMG_RE = re.compile(r'!\[([^\]]*)\]\(([^)]+)\)')
_LINKED_IMG_RE = re.compile(
    r'\[!\[([^\]]*)\]\(([^)]+)\)\]\(([^)]+)\)',
)
# Multi-line linked image: [![alt](img)...content...](product_url)
# Used by sites (e.g. DocMorris) where product cards span multiple lines.
_MULTILINE_LINKED_IMG_RE = re.compile(
    r'\[!\[([^\]]*)\]\(([^)]+)\)([\s\S]*?)\]\(([^)]+)\)',
)

# ── Navigation URL path segments to exclude ─────────────────────────
_NAV_FIRST_SEGMENTS = frozenset({
    'impressum', 'kontakt', 'kontaktformular', 'agb', 'datenschutz',
    'warenkorb', 'cart', 'login', 'register', 'registrieren', 'konto',
    'account', 'about', 'ueber-uns', 'hilfe', 'help', 'faq', 'versand',
    'shipping', 'payment', 'bezahlung', 'newsletter', 'presse', 'jobs',
    'karriere', 'sitemap', 'cookie', 'privacy', 'terms',
    # Common category / editorial / landing page segments
    'ratgeber', 'magazin', 'marken', 'angebote', 'lp', 'rezepte',
    'search', 'suche', 'kategorie', 'kategorien', 'service',
    'blog', 'news', 'aktionen', 'gutschein', 'gutscheine',
    'wunschliste', 'wishlist', 'merkliste',
    'medikamenten-lexikon', 'lexikon',
})

# ── Non-product link names to exclude ────────────────────────────
_JUNK_NAMES = frozenset({
    'bannerbild', 'banner', 'n\xe4chste seite', 'nächste seite',
    'vorherige seite', 'mehr anzeigen', 'alle anzeigen',
    'kategorien', 'kategorie', 'magazin', 'angebote', 'kontakt',
    'videoberatung', 'rezept-bonus', 'rezept-abo', 'freiumschl\xe4ge',
    'freiumschläge', 'next page', 'previous page', 'load more',
    'alle produkte', 'mehr erfahren', 'jetzt entdecken',
    'kostenlose lieferung', 'newsletter',
    'zurück', 'suchergebnisse filtern',
    'zurück zu arzneimittel & gesundheit',
})

# ── Fuzzy-merge stopwords ───────────────────────────────────────────
_STOPWORDS = frozenset({
    '', '-', '–', 'und', 'mit', 'für', 'von', 'aus',
    'der', 'die', 'das', 'den', 'dem', 'ein', 'eine',
    'oder', 'the', 'and', 'for', 'with', 'from', 'in', 'er',
})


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


# =====================================================================
# Multi-line linked image extraction
# =====================================================================

def _extract_multiline_linked_images(
    markdown: str,
    domain: str = "",
    product_url_regex: str | None = None,
) -> list[dict]:
    """Extract products from multi-line linked images.

    Some sites render product cards as markdown links spanning multiple
    lines with ``\\`` continuations::

        [![Product Name](img_url)\\\\
        \\\\
        Product Name\\\\
        \\\\
        200 St • Tabletten\\\\
        ...
        ~~16,41 €~~\\\\
        ...
        Verkaufspreis:13,99 €...](product_url "title")

    The standard single-line regexes miss these.  This function scans
    the full markdown text and extracts name, image, URL, price, and
    review count from each match.
    """
    products: list[dict] = []
    seen_urls: set[str] = set()

    for m in _MULTILINE_LINKED_IMG_RE.finditer(markdown):
        alt_text = m.group(1).strip()
        img_url = m.group(2).strip()
        middle = m.group(3)
        raw_url = m.group(4).strip().split('"')[0].strip().rstrip(')')

        # Skip single-line linked images (no content between image and URL).
        # These are better handled by the standard link-based parser which
        # scans nearby lines for price/rating data.
        if not middle.strip():
            continue

        if not _is_product_url(raw_url, domain, product_url_regex):
            continue
        if raw_url in seen_urls:
            continue
        if not alt_text or len(alt_text) < 3 or _is_junk_name(alt_text):
            continue

        seen_urls.add(raw_url)

        # Parse price, rating, review count from middle content
        price = None
        price_old = None
        rating = None
        review_count = None

        pm = _PRICE_RE.search(middle)
        if pm:
            price = _safe_float((pm.group(1) or pm.group(2)).replace(',', '.'))
        opm = _OLD_PRICE_RE.search(middle)
        if opm:
            price_old = _safe_float(opm.group(1).replace(',', '.'))
        # Strikethrough price: ~~16,41 €~~
        strike_m = re.search(r'~~(\d+[.,]\d{2})\s*€~~', middle)
        if strike_m:
            price_old = _safe_float(strike_m.group(1).replace(',', '.'))
        # "Verkaufspreis:" line often has the actual price
        vp_m = re.search(r'Verkaufspreis\s*:?\s*(\d+[.,]\d{2})\s*€', middle)
        if vp_m:
            price = _safe_float(vp_m.group(1).replace(',', '.'))
        rm = _RATING_RE.search(middle)
        if rm:
            rating = _safe_float(
                (rm.group(1) or rm.group(2) or rm.group(3)).replace(',', '.')
            )
        rcm = _REVIEW_COUNT_RE.search(middle)
        if rcm:
            review_count = int(rcm.group(1))
        elif not rating:
            # DocMorris uses standalone (156) for review count
            paren_m = re.search(r'\((\d+)\)', middle)
            if paren_m:
                review_count = int(paren_m.group(1))

        products.append({
            'name': alt_text,
            'url': raw_url,
            'price': price,
            'price_old': price_old,
            'rating': rating,
            'review_count': review_count,
            'image_url': img_url,
        })

    return products


# ── HTML rating extraction ──────────────────────────────────────────

_ARIA_RATING_RE = re.compile(
    r'aria-label="(\d+[.,]\d+)\s+von\s+5\s+Sternen\s+\((\d+)\s+Bewertungen?\)"',
    re.IGNORECASE,
)


def _enrich_ratings_from_html(products: list[dict], html: str) -> None:
    """Add ratings from HTML aria-label attributes to parsed products.

    Sites like DocMorris render star ratings as SVG with
    ``aria-label="4.79 von 5 Sternen (156 Bewertungen)"``.
    This function extracts those values and merges them into the
    product list by matching on ``review_count``.
    """
    if not html:
        return

    # Build lookup: review_count → rating
    rating_map: dict[int, float] = {}
    for m in _ARIA_RATING_RE.finditer(html):
        rating = float(m.group(1).replace(',', '.'))
        count = int(m.group(2))
        rating_map[count] = rating

    if not rating_map:
        return

    for product in products:
        rc = product.get('review_count')
        if rc and rc in rating_map and not product.get('rating'):
            product['rating'] = rating_map[rc]


def _enrich_prices_from_html(
    products: list[dict],
    html: str,
    domain: str = "",
    product_url_regex: str | None = None,
) -> None:
    """Enrich markdown-parsed products with price/rating data from HTML.

    Used for JS-heavy shops (e.g. dm.de) where the Firecrawl markdown
    contains product links but prices are only in the rendered HTML
    (e.g. encoded as ``3,25&nbsp;€`` inside React component spans).

    Matches products by URL (normalized: strips domain prefix and query
    string so relative ``/path.html`` matches absolute
    ``https://www.dm.de/path.html``).
    """
    if not html or not products:
        return

    html_items = extract_products_from_html(
        html, domain=domain, product_url_regex=product_url_regex,
    )
    if not html_items:
        return

    # Build URL → item map; strip scheme+host for flexible matching
    def _norm_url(u: str) -> str:
        u = u.strip().rstrip('/')
        if '://' in u:
            # Keep only path+query
            from urllib.parse import urlparse as _up
            parsed = _up(u)
            return (parsed.path or '').rstrip('/')
        return u

    url_data: dict[str, dict] = {}
    for item in html_items:
        key = _norm_url(item.get('url', ''))
        if key:
            url_data[key] = item

    for product in products:
        key = _norm_url(product.get('url', ''))
        if not key:
            continue
        html_item = url_data.get(key)
        if not html_item:
            continue

        if product.get('price') is None and html_item.get('price') is not None:
            product['price'] = html_item['price']
        if product.get('price_old') is None and html_item.get('price_old') is not None:
            product['price_old'] = html_item['price_old']
        if product.get('rating') is None and html_item.get('rating') is not None:
            product['rating'] = html_item['rating']
        if product.get('review_count') is None and html_item.get('review_count') is not None:
            product['review_count'] = html_item['review_count']
        if not product.get('image_url') and html_item.get('image_url'):
            product['image_url'] = html_item['image_url']


# =====================================================================
# Multi-line link block extraction
# =====================================================================

_SKIP_IMG_WORDS = ('wishlist', 'wunschliste', 'symbol', 'icon',
                   'rating', 'star', 'badge', 'deals')
_SKIP_TEXT_PARTS = ('Versand', 'Verkäufer', 'Lieferung', 'Gesponsert',
                    'Wunschliste', 'Gutschein', 'Referenzpreis',
                    'Weitere Informationen', '€/')


def _extract_link_blocks(
    markdown: str,
    domain: str = "",
    product_url_regex: str | None = None,
) -> list[dict]:
    """Extract products from multi-line ``[content](product_url)`` blocks.

    Some sites (e.g. Kaufland) wrap entire product cards — images, name,
    rating stars, price, seller — inside a single markdown link spanning
    many lines.  The standard single-line parsers miss these.

    This function locates ``](product_url)`` closers and scans backwards
    for the matching ``[`` opener, then extracts product data from the
    enclosed content.
    """
    products: list[dict] = []
    seen_urls: set[str] = set()

    for m in re.finditer(r'\]\(([^)]+)\)', markdown):
        raw_url = m.group(1).strip().split('"')[0].strip()
        if not raw_url or not _is_product_url(raw_url, domain, product_url_regex):
            continue
        if raw_url in seen_urls:
            continue

        end_pos = m.start()  # position of the ']'

        # Find matching '[' with bracket counting
        depth = 0
        start_pos = None
        for i in range(end_pos - 1, max(-1, end_pos - 10000), -1):
            if markdown[i] == ']':
                depth += 1
            elif markdown[i] == '[':
                if depth == 0:
                    start_pos = i
                    break
                depth -= 1

        if start_pos is None:
            continue

        content = markdown[start_pos + 1 : end_pos]
        # Only process multi-line blocks with embedded images
        if '\n' not in content or len(content) < 50 or '![' not in content:
            continue

        # ── product image (skip decorative/UI icons) ────────────────
        product_image = ''
        img_alt = ''
        for img_m in _IMG_RE.finditer(content):
            alt = img_m.group(1).strip()
            iurl = img_m.group(2).strip()
            if not alt or len(alt) < 5:
                continue
            low_alt = alt.lower()
            low_url = iurl.lower()
            if any(w in low_alt for w in _SKIP_IMG_WORDS):
                continue
            if any(w in low_url for w in _SKIP_IMG_WORDS):
                continue
            img_alt = alt
            product_image = iurl
            break

        # ── product name from plain text lines ──────────────────────
        product_name = ''
        for line in content.split('\n'):
            text = line.strip().rstrip('\\').strip()
            if not text or len(text) < 10:
                continue
            if text.startswith('!') or text.startswith('['):
                continue
            if _IMG_RE.search(text):
                continue
            if _PRICE_RE.search(text):
                continue
            if any(s in text for s in _SKIP_TEXT_PARTS):
                continue
            if text.startswith('-') and '%' in text[:6]:
                continue
            product_name = text
            break

        # Fallback to image alt text
        if not product_name and img_alt:
            product_name = img_alt
            for prefix in ('Produktbild von ', 'Product image of '):
                if product_name.startswith(prefix):
                    product_name = product_name[len(prefix):]

        if not product_name:
            continue

        # ── price ───────────────────────────────────────────────────
        price = None
        price_old = None
        pm = _PRICE_RE.search(content)
        if pm:
            price = _safe_float((pm.group(1) or pm.group(2)).replace(',', '.'))
        opm = _OLD_PRICE_RE.search(content)
        if opm:
            price_old = _safe_float(opm.group(1).replace(',', '.'))

        # Discount detection: reference price first, actual price second
        if price and not price_old and re.search(r'Referenzpreis|-\d+\s*%', content):
            all_prices = list(_PRICE_RE.finditer(content))
            if len(all_prices) >= 2:
                p2 = all_prices[1]
                actual = _safe_float((p2.group(1) or p2.group(2)).replace(',', '.'))
                if actual and actual < price:
                    price_old = price
                    price = actual

        # ── rating + reviews ────────────────────────────────────────
        rating = None
        rm = _RATING_RE.search(content)
        if rm:
            rating = _safe_float(
                (rm.group(1) or rm.group(2) or rm.group(3)).replace(',', '.')
            )

        review_count = None
        rcm = _REVIEW_COUNT_RE.search(content)
        if rcm:
            review_count = int(rcm.group(1))

        seen_urls.add(raw_url)
        products.append({
            'name': product_name,
            'url': raw_url,
            'price': price,
            'price_old': price_old,
            'rating': rating,
            'review_count': review_count,
            'image_url': product_image,
        })

    return products


# =====================================================================
# Public API
# =====================================================================

def parse_products_from_markdown(
    markdown: str,
    domain: str = "",
    product_url_regex: str | None = None,
    html: str = "",
) -> list[dict]:
    """Extract products from markdown using link-based parsing.

    Finds ``[name](url)`` links that look like product pages, then
    scans nearby lines for price, rating, review count, and image data.

    Args:
        markdown: Raw markdown from Firecrawl.
        domain: Website domain for filtering links
            (e.g. ``"www.shop-apotheke.com"``).
        product_url_regex: Optional regex that product URLs must match.
        html: Optional HTML from Firecrawl for enriching ratings.

    Returns:
        List of dicts with keys: ``name``, ``url``, ``price``,
        ``price_old``, ``rating``, ``review_count``, ``image_url``.
    """
    # Pre-pass: extract multi-line linked images (e.g. DocMorris product cards)
    multiline_products = _extract_multiline_linked_images(
        markdown, domain, product_url_regex,
    )
    if multiline_products:
        _enrich_ratings_from_html(multiline_products, html)
        # Also enrich prices from HTML if most products are missing price
        # (e.g. dm.de renders prices only in JS-rendered HTML, not in markdown)
        if html:
            missing_price = sum(1 for p in multiline_products if p.get('price') is None)
            if missing_price > len(multiline_products) // 2:
                _enrich_prices_from_html(
                    multiline_products, html, domain, product_url_regex,
                )
        return multiline_products

    # Pre-pass: multi-line [content](url) blocks (e.g. Kaufland product cards)
    link_block_products = _extract_link_blocks(markdown, domain, product_url_regex)
    if link_block_products:
        return link_block_products

    lines = markdown.split('\n')

    # Phase 1: extract linked images  [![alt](img)](url)
    linked_images: dict[int, tuple[str, str, str]] = {}
    for i, line in enumerate(lines):
        for m in _LINKED_IMG_RE.finditer(line):
            url = m.group(3).strip().split('"')[0].strip().rstrip(')')
            if _is_product_url(url, domain, product_url_regex):
                linked_images[i] = (
                    m.group(1).strip(),   # alt text = name
                    m.group(2).strip(),   # image URL
                    url,                  # product URL
                )

    # Phase 2: collect product links  [name](url)
    product_links: list[tuple[int, str, str, str]] = []  # (line, name, url, img)

    # Collect URLs already captured by linked images so that duplicate
    # plain-text links on nearby lines don't shrink the scan window.
    linked_image_urls: set[str] = set()
    for line_num, (name, img_url, prod_url) in linked_images.items():
        name = re.sub(r'\*{1,2}|_{1,2}', '', name).strip()
        if name and len(name) >= 3 and not _is_junk_name(name):
            product_links.append((line_num, name, prod_url, img_url))
            linked_image_urls.add(prod_url)

    for i, line in enumerate(lines):
        if i in linked_images:
            continue
        for m in _LINK_RE.finditer(line):
            raw_name = m.group(1).strip()
            if raw_name.startswith('!['):
                continue
            name = re.sub(r'\*{1,2}|_{1,2}', '', raw_name).strip()
            url = m.group(2).strip().split('"')[0].strip().rstrip(')')
            if not name or len(name) < 3 or _is_junk_name(name):
                continue
            # Skip if this URL was already captured by a linked image
            if url in linked_image_urls:
                continue
            if _is_product_url(url, domain, product_url_regex):
                product_links.append((i, name, url, ''))

    product_links.sort(key=lambda x: x[0])

    if not product_links:
        image_products = parse_image_blocks(markdown)

        # Fallback for JS-heavy shops: markdown may contain images/prices but no
        # product links, while HTML still contains usable <a href> product URLs.
        if html:
            url_map = extract_product_urls_from_html(
                html, domain=domain, product_url_regex=product_url_regex,
            )
            if image_products and url_map:
                merged = merge_products_with_urls(image_products, url_map)
                if merged:
                    _enrich_ratings_from_html(merged, html)
                    return merged

            html_products = extract_products_from_html(
                html, domain=domain, product_url_regex=product_url_regex,
            )
            if html_products:
                _enrich_ratings_from_html(html_products, html)
                return html_products

        return image_products

    # Phase 3: extract nearby data for each product
    products: list[dict] = []
    seen_urls: set[str] = set()

    for idx, (line_num, name, url, img_url) in enumerate(product_links):
        if url in seen_urls:
            continue
        seen_urls.add(url)

        next_line = (
            product_links[idx + 1][0]
            if idx + 1 < len(product_links)
            else len(lines)
        )
        scan_end = min(next_line, line_num + 40)

        data = _extract_nearby_data(lines, line_num, scan_end)
        data['name'] = name
        data['url'] = url
        if img_url and not data.get('image_url'):
            data['image_url'] = img_url
        products.append(data)

    # Phase 4: if HTML provided, enrich products missing price/rating from HTML.
    # Needed for JS-heavy sites (e.g. dm.de) where markdown contains product
    # links but prices are only in the rendered HTML (e.g. as &nbsp;€ spans).
    if html and products:
        missing_price = sum(1 for p in products if p.get('price') is None)
        logger.debug("Phase 4: %d/%d products missing price", missing_price, len(products))
        if missing_price > len(products) // 2:
            _enrich_prices_from_html(products, html, domain, product_url_regex)

    return products


def parse_image_blocks(
    markdown: str,
    image_domain_pattern: str = "",
) -> list[dict]:
    """Extract products from image blocks (JS-rendered markdown).

    Parses ``![Product Name](image_url)`` lines followed by price/review
    data.  Used alone or as part of dual-mode scraping.

    Args:
        markdown: Raw markdown (typically from JS-rendered scrape).
        image_domain_pattern: Optional regex to filter image domains
            (e.g. ``r'i\\\\.otto\\\\.de'``).

    Returns:
        List of dicts with keys: ``name``, ``price``, ``review_count``,
        ``image_url``.
    """
    products: list[dict] = []
    lines = markdown.split('\n')
    i = 0

    while i < len(lines):
        img_m = _IMG_RE.search(lines[i])
        if img_m:
            alt_text = img_m.group(1).strip()
            img_url = img_m.group(2).strip()

            if image_domain_pattern and not re.search(
                image_domain_pattern, img_url,
            ):
                i += 1
                continue

            if alt_text and len(alt_text) >= 3:
                scan_end = min(i + 10, len(lines))
                data = _extract_nearby_data(
                    lines, i + 1, scan_end, stop_on_image=True,
                )
                data['name'] = alt_text
                data['image_url'] = img_url
                products.append(data)
        i += 1

    return products


def parse_link_urls(
    markdown: str,
    domain: str = "",
    product_url_regex: str | None = None,
) -> dict[str, str]:
    """Extract ``name_key → URL`` mapping from markdown links.

    Used in dual-mode scraping to get product URLs from a static scrape.

    Returns:
        Dict mapping lowercased name prefix (50 chars) to product URL.
    """
    url_map: dict[str, str] = {}
    for m in _LINK_RE.finditer(markdown):
        raw_name = m.group(1).strip()
        if raw_name.startswith('!['):
            continue
        name = re.sub(r'\*{1,2}|_{1,2}', '', raw_name).strip()
        url = m.group(2).strip().split('"')[0].strip().rstrip(')')
        if name and url and _is_product_url(url, domain, product_url_regex):
            key = name[:50].lower()
            if key not in url_map:
                url_map[key] = url
    return url_map


def merge_products_with_urls(
    products: list[dict],
    url_map: dict[str, str],
) -> list[dict]:
    """Merge product data (from image blocks) with URLs (from links).

    Four-stage fuzzy matching:

    1. Exact prefix (first 50 chars, lowercased)
    2. Substring (40-char prefix in either direction)
    3. Word-set overlap (≥3 significant words)
    4. URL-slug matching (normalised name vs URL path slug)
    """
    link_words: dict[str, set[str]] = {}
    for link_key in url_map:
        words = set(re.split(r'[\s\-–,]+', link_key)) - _STOPWORDS
        link_words[link_key] = words

    # Build URL-slug index for Stage 4
    url_slugs: dict[str, str] = {}  # slug → url
    for link_url in url_map.values():
        slug = _url_to_slug(link_url)
        if slug:
            url_slugs[slug] = link_url

    used_urls: set[str] = set()
    merged: list[dict] = []

    for item in products:
        name = item.get('name', '')
        key = name[:50].lower()
        url = url_map.get(key)

        # Stage 2: substring match
        if not url:
            name_lower = name.lower()
            for link_key, link_url in url_map.items():
                if link_url in used_urls:
                    continue
                if name_lower[:40] in link_key or link_key[:40] in name_lower:
                    url = link_url
                    break

        # Stage 3: word-set overlap
        if not url:
            js_words = set(re.split(r'[\s\-–,]+', name.lower())) - _STOPWORDS
            best_overlap = 0
            best_url = None
            for link_key, link_url in url_map.items():
                if link_url in used_urls:
                    continue
                lw = link_words.get(link_key, set())
                overlap = len(js_words & lw)
                if overlap > best_overlap and overlap >= 3:
                    best_overlap = overlap
                    best_url = link_url
            if best_url:
                url = best_url

        # Stage 4: URL-slug matching
        if not url:
            name_slug = _name_to_slug(name)
            if len(name_slug) >= 10:
                best_match_len = 0
                best_slug_url = None
                for slug, slug_url in url_slugs.items():
                    if slug_url in used_urls:
                        continue
                    # Compare first 30 chars of normalised slugs
                    prefix_len = min(30, len(name_slug), len(slug))
                    if name_slug[:prefix_len] == slug[:prefix_len]:
                        if prefix_len > best_match_len:
                            best_match_len = prefix_len
                            best_slug_url = slug_url
                if best_slug_url:
                    url = best_slug_url

        if url:
            item['url'] = url
            used_urls.add(url)
        merged.append(item)

    return merged


# HTML image extraction patterns
_HTML_IMG_SRC_RE = re.compile(
    r'<img[^>]+?(?:data-src|data-srcset|srcset)=["\']([^"\'>]+)["\']',
    re.IGNORECASE,
)
_HTML_IMG_ALT_RE = re.compile(
    r'<img[^>]+?alt=["\']([^"\'>]*)["\']',
    re.IGNORECASE,
)
_HTML_IMG_FULL_RE = re.compile(
    r'<img([^>]+)>',
    re.IGNORECASE,
)

# Known placeholder image patterns to filter out
_PLACEHOLDER_PATTERNS = (
    'platzhalter',
    'placeholder',
    'no-image',
    'noimage',
    'default-image',
    'missing',
    'blank.gif',
    'pixel.gif',
    'spacer.gif',
)


def extract_images_from_html(
    html: str,
    image_domain: str = '',
) -> dict[str, str]:
    """Extract product images from HTML ``data-src``/``srcset`` attributes.

    Returns a dict mapping lowercased alt-text prefix (50 chars) to image URL.
    Filters out known placeholder images.
    """
    images: dict[str, str] = {}
    for img_tag in _HTML_IMG_FULL_RE.finditer(html):
        attrs = img_tag.group(1)

        # Get alt text
        alt_m = re.search(r'alt=["\']([^"\'>]*)["\']', attrs, re.IGNORECASE)
        alt = alt_m.group(1).strip() if alt_m else ''
        if not alt or len(alt) < 3:
            continue

        # Try data-src, data-srcset, srcset (prefer over src)
        img_url = ''
        for attr in ('data-src', 'data-srcset', 'srcset'):
            m = re.search(
                rf'{attr}=["\']([^"\'>]+)["\']', attrs, re.IGNORECASE,
            )
            if m:
                raw = m.group(1).strip()
                # srcset may have multiple URLs; take the first
                img_url = raw.split(',')[0].split()[0].strip()
                break

        # Fall back to src if no data-src found
        if not img_url:
            m = re.search(r'\bsrc=["\']([^"\'>]+)["\']', attrs, re.IGNORECASE)
            if m:
                img_url = m.group(1).strip()

        if not img_url:
            continue

        # Filter out placeholders
        url_lower = img_url.lower()
        if any(p in url_lower for p in _PLACEHOLDER_PATTERNS):
            continue

        # Filter by domain if specified
        if image_domain and image_domain not in img_url:
            continue

        key = alt[:50].lower()
        if key not in images:
            images[key] = img_url

    return images


def is_placeholder_image(url: str) -> bool:
    """Return True if the URL is a known placeholder/dummy image."""
    if not url:
        return True
    url_lower = url.lower()
    return any(p in url_lower for p in _PLACEHOLDER_PATTERNS)


# HTML link patterns for product URL extraction
_HTML_LINK_RE = re.compile(
    r'<a\s[^>]*?href=["\']([^"\']+)["\'][^>]*>(.*?)</a>',
    re.IGNORECASE | re.DOTALL,
)
_HTML_TAG_RE = re.compile(r'<[^>]+>')
_HTML_ENTITY_RE = re.compile(r'&(?:amp|lt|gt|quot|apos|nbsp|#\d+|#x[\da-fA-F]+);')


def extract_product_urls_from_html(
    html: str,
    domain: str = '',
    product_url_regex: str | None = None,
) -> dict[str, str]:
    """Extract product URLs from HTML ``<a href>`` tags.

    Extracts the link text (visible name) and href, filtering for
    product URLs. Returns a dict mapping lowercased name prefix (50 chars)
    to product URL.
    """
    url_map: dict[str, str] = {}
    for m in _HTML_LINK_RE.finditer(html):
        href = m.group(1).strip()
        inner_html = m.group(2).strip()

        if not _is_product_url(href, domain, product_url_regex):
            continue

        # Strip HTML tags from inner content to get plain text name
        name = _HTML_TAG_RE.sub('', inner_html).strip()
        name = _HTML_ENTITY_RE.sub(' ', name).strip()
        # Collapse whitespace
        name = re.sub(r'\s+', ' ', name).strip()

        if not name or len(name) < 3:
            continue

        key = name[:50].lower()
        if key not in url_map:
            url_map[key] = href

    return url_map


def extract_products_from_html(
    html: str,
    domain: str = '',
    product_url_regex: str | None = None,
) -> list[dict]:
    """Extract minimal product rows directly from HTML link blocks."""
    products: list[dict] = []
    seen_urls: set[str] = set()

    for m in _HTML_LINK_RE.finditer(html):
        href = m.group(1).strip()
        inner_html = m.group(2).strip()

        if not _is_product_url(href, domain, product_url_regex):
            continue

        name = _HTML_TAG_RE.sub('', inner_html).strip()
        name = _HTML_ENTITY_RE.sub(' ', name).strip()
        name = re.sub(r'\s+', ' ', name).strip()
        if not name or len(name) < 3 or _is_junk_name(name):
            continue

        if href in seen_urls:
            continue
        seen_urls.add(href)

        window_start = max(0, m.start() - 500)
        window_end = min(len(html), m.end() + 1500)
        nearby = html[window_start:window_end]

        price = None
        price_old = None
        rating = None
        review_count = None

        pm = _PRICE_RE.search(nearby)
        if pm:
            price = _safe_float(pm.group(1).replace(',', '.'))
        else:
            # Fallback: aria/sr-only text like "Preis: 3,25" (dm.de style)
            apm = _ARIA_PRICE_RE.search(nearby)
            if apm:
                price = _safe_float(apm.group(1).replace(',', '.'))

        po = _OLD_PRICE_RE.search(nearby)
        if po:
            price_old = _safe_float(po.group(1).replace(',', '.'))

        rm = _RATING_RE.search(nearby)
        if rm:
            rating_raw = next((g for g in rm.groups() if g), None)
            rating = _safe_float(rating_raw.replace(',', '.')) if rating_raw else None

        # Fallback: aria/sr-only text like "X Sterne" (X,X von 5)
        if rating is None:
            stars_m = re.search(r'(\d[,.]?\d*)\s*(?:von\s*5\s*)?Sterne', nearby, re.IGNORECASE)
            if stars_m:
                rating = _safe_float(stars_m.group(1).replace(',', '.'))

        cm = _REVIEW_COUNT_RE.search(nearby)
        if cm:
            review_count = _safe_int(cm.group(1))
        else:
            # Fallback: "X Bewertungen" plain text (no parens)
            if review_count is None:
                rv_m = re.search(r'(\d+)\s+Bewertungen?', nearby, re.IGNORECASE)
                if rv_m:
                    review_count = _safe_int(rv_m.group(1))

        image_url = ''
        img = re.search(r'<img[^>]+(?:data-src|src)=["\']([^"\']+)["\']', nearby, re.IGNORECASE)
        if img:
            image_url = img.group(1).strip()

        products.append({
            'name': name,
            'url': href,
            'price': price,
            'price_old': price_old,
            'rating': rating,
            'review_count': review_count,
            'image_url': image_url,
        })

    return products


def scrape_page_markdown(
    app,
    url: str,
    actions: list[dict] | None = None,
    timeout: int = 60000,
    include_html: bool = False,
):
    """Fetch page markdown via Firecrawl.

    Args:
        app: ``FirecrawlApp`` instance.
        url: Page URL.
        actions: Optional JS actions (wait, scroll) for dynamic pages.
        timeout: Request timeout in milliseconds.
        include_html: If ``True``, also return HTML content.

    Returns:
        Markdown string (empty on failure), or ``(markdown, html)`` tuple
        when *include_html* is ``True``.
    """
    formats = ['markdown']
    if include_html:
        formats.append('html')

    params: dict = {
        'formats': formats,
        'timeout': timeout,
    }
    if actions:
        params['actions'] = actions

    try:
        result = app.scrape_url(url, params=params)
        if isinstance(result, dict):
            md = result.get('markdown', '')
            if include_html:
                return md, result.get('html', '')
            return md
        md = getattr(result, 'markdown', '') or ''
        if include_html:
            return md, getattr(result, 'html', '') or ''
        return md
    except Exception as exc:
        message = str(exc)
        lower_message = message.lower()
        if (
            "insufficient credits" in lower_message
            or "payment required" in lower_message
            or "unauthorized" in lower_message
            or "invalid api key" in lower_message
        ):
            raise RuntimeError(message) from exc

        logger.warning("Firecrawl scrape failed for %s: %s", url, exc)
        if include_html:
            return '', ''
        return ''


# =====================================================================
# Internal helpers
# =====================================================================

def _is_product_url(
    url: str,
    domain: str,
    product_url_regex: str | None,
) -> bool:
    """Determine whether a URL is likely a product page."""
    url_stripped = url.strip()
    url_lower = url_stripped.lower()

    if url_lower.startswith(('javascript:', 'mailto:', 'tel:', '#', 'data:')):
        return False

    if domain and domain.lower() not in url_lower:
        if not url_lower.startswith('/'):
            return False

    if product_url_regex:
        return bool(re.search(product_url_regex, url_stripped))

    parsed = urlparse(url_stripped)
    path = parsed.path.strip('/')
    if not path or len(path) < 3:
        return False

    # Reject pagination / internal search links
    qs = parsed.query.lower()
    if 'page=' in qs and ('query=' in qs or 'q=' in qs or 'search' in path.lower()):
        return False

    segments = path.lower().split('/')
    if segments and segments[0] in _NAV_FIRST_SEGMENTS:
        return False

    return True


def _is_junk_name(name: str) -> bool:
    """Return True if the name looks like a banner/navigation element."""
    lower = name.strip().lower()
    if lower in _JUNK_NAMES:
        return True
    # Very short generic names (< 4 chars) or names that are just icons/emojis
    if len(lower) < 3:
        return True
    # Pagination links like "Go to page 2"
    if re.match(r'^go to page \d+$', lower):
        return True
    return False


_UMLAUT_MAP = str.maketrans({
    'ä': 'ae', 'ö': 'oe', 'ü': 'ue', 'ß': 'ss',
    'Ä': 'ae', 'Ö': 'oe', 'Ü': 'ue',
    'é': 'e', 'è': 'e', 'ê': 'e', 'ë': 'e',
    'á': 'a', 'à': 'a', 'â': 'a',
    'ó': 'o', 'ò': 'o', 'ô': 'o',
    'ú': 'u', 'ù': 'u', 'û': 'u',
    'í': 'i', 'ì': 'i', 'î': 'i',
    '®': '', '™': '', '©': '', '–': '-', '—': '-',
})


def _name_to_slug(name: str) -> str:
    """Normalise a product name to a URL-slug-like string."""
    s = name.lower().translate(_UMLAUT_MAP)
    s = re.sub(r'[^a-z0-9]+', '-', s).strip('-')
    return s


def _url_to_slug(url: str) -> str:
    """Extract the product-slug portion from a URL path."""
    parsed = urlparse(url)
    path = parsed.path.strip('/')
    # Take the last meaningful segment (e.g. after /p/)
    parts = path.split('/')
    slug = parts[-1] if parts else ''
    # Remove trailing hash/query artefacts
    slug = slug.split('?')[0].split('#')[0].strip('-')
    return slug


def _extract_nearby_data(
    lines: list[str],
    start: int,
    end: int,
    stop_on_image: bool = False,
) -> dict:
    """Scan lines for price, rating, review count, and image URL."""
    price = None
    price_old = None
    rating = None
    review_count = None
    image_url = ''

    for j in range(start, min(end, len(lines))):
        line = lines[j]

        if stop_on_image and j > start and _IMG_RE.search(line):
            # Don't stop on lines with only decorative images (empty alt
            # text) such as rating stars — they often carry rating text.
            if any(m.group(1).strip() for m in _IMG_RE.finditer(line)):
                break

        if price is None:
            # Skip per-unit prices like "0,08 € / 1 St"
            if '/ 1 ' not in line:
                pm = _PRICE_RE.search(line)
                if pm:
                    price = (pm.group(1) or pm.group(2)).replace(',', '.')

        if price_old is None:
            om = _OLD_PRICE_RE.search(line)
            if om:
                price_old = om.group(1).replace(',', '.')

        if rating is None:
            rm = _RATING_RE.search(line)
            if rm:
                val = rm.group(1) or rm.group(2) or rm.group(3)
                rating = val.replace(',', '.')

        if review_count is None:
            rcm = _REVIEW_COUNT_RE.search(line)
            if rcm:
                review_count = rcm.group(1)
            else:
                pnm = _PAREN_NUMBER_RE.search(line.strip())
                if pnm:
                    review_count = pnm.group(1)

        if not image_url:
            im = _IMG_RE.search(line)
            if im:
                image_url = im.group(2).strip()

    return {
        'price': price,
        'price_old': price_old,
        'rating': rating,
        'review_count': review_count,
        'image_url': image_url,
    }
