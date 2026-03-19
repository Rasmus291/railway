"""Stable external-ID generation for scraped products.

Instead of hashing the raw URL (which may include tracking params, session
IDs, or other volatile parts), this module:

1. Extracts a **native platform article ID** from the URL when possible
   (DocMorris article numbers, Otto product codes, etc.).
2. Falls back to **normalising the URL** (strip query params, fragment,
   trailing slash) before hashing — so the same product page always
   yields the same hash regardless of tracking params.
3. If there is no URL at all, normalises the product name (lowercase,
   collapse whitespace) before hashing.
"""

from __future__ import annotations

import hashlib
import re
from urllib.parse import urlparse


# ── Platform-specific ID extractors ────────────────────────────────
# Each pattern maps a URL-path regex to a group that yields a stable ID.
# The extracted ID is returned directly (no hashing needed).

_PLATFORM_EXTRACTORS: list[tuple[re.Pattern, str]] = [
    # Amazon: /dp/B00VU54RGC/ or /dp/B00VU54RGC  → "B00VU54RGC"
    (re.compile(r'amazon\.\w+/.+/dp/([A-Z0-9]{10})'), 'amazon'),
    # eBay: /itm/12345  → "12345"
    (re.compile(r'ebay\.\w+/itm/(?:[^/]+/)?(\d+)'), 'ebay'),
    # DocMorris: /product-slug/12345678  → "12345678"
    (re.compile(r'docmorris\.de/.+/(\d{6,})$'), 'docmorris'),
    # Otto: /p/slug-S01CI0KF/  → "S01CI0KF"
    (re.compile(r'otto\.de/p/.+-([A-Z0-9]{8,})/?\s*$'), 'otto'),
    # Shop Apotheke: /product-slug-12345678.html  → "12345678"
    (re.compile(r'shop-apotheke\.com/.+-(\d{6,})\.html'), 'shop-apotheke'),
    # Lidl: /p/name/p12345  → "12345"
    (re.compile(r'lidl\.de/.+/p(\d+)'), 'lidl'),
    # Decathlon: /name-p-12345.html  → "12345"
    (re.compile(r'decathlon\.de/.+-p-(\d+)\.html'), 'decathlon'),
    # REWE: /p/name/12345  → "12345"
    (re.compile(r'rewe\.de/produkte/.+/(\d{4,})'), 'rewe'),
    # Hood: /i/name/12345.htm  → "12345"
    (re.compile(r'hood\.de/i/.+/(\d+)\.htm'), 'hood'),
    # Etsy listing: /listing/12345/name  → "12345"
    (re.compile(r'etsy\.com/.+/listing/(\d+)'), 'etsy'),
]


def stable_external_id(url: str, name: str = "") -> str:
    """Return a stable external ID for a product.

    Priority:
    1. Native platform article ID extracted from the URL.
    2. MD5 hash of the **normalised** URL (no query/fragment/trailing-slash).
    3. MD5 hash of the **normalised** product name (lowered, collapsed ws).
    """
    if url:
        # 1. Try to extract a native article ID
        native_id = _extract_native_id(url)
        if native_id:
            return native_id

        # 2. Normalise URL then hash (skip tracking redirects)
        normalised = _normalise_url(url)
        if normalised:
            return hashlib.md5(normalised.encode()).hexdigest()[:16]

    # 3. Name-only fallback
    if name:
        normalised_name = re.sub(r'\s+', ' ', name.strip().lower())
        return hashlib.md5(normalised_name.encode()).hexdigest()[:16]

    return hashlib.md5(b"").hexdigest()[:16]


def _extract_native_id(url: str) -> str:
    """Try platform-specific regex patterns to pull a stable article ID."""
    for pattern, _label in _PLATFORM_EXTRACTORS:
        m = pattern.search(url)
        if m:
            return m.group(1)
    return ""


def _normalise_url(url: str) -> str:
    """Strip query params, fragment, trailing slash, lowercase.

    Returns empty string for tracking/redirect URLs that aren't real
    product pages (e.g. Amazon ``/sspa/click``).
    """
    parsed = urlparse(url)
    path = parsed.path.rstrip("/")
    # Tracking redirects are not stable product URLs
    if path in ("/sspa/click", "/gp/slredirect"):
        return ""
    return f"{parsed.scheme}://{parsed.netloc}{path}".lower()
