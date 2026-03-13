"""Shared normalizer — transforms raw ScrapedProduct data into a clean,
unified form regardless of the source connector.

Every ScrapedProduct passes through :func:`normalize_product` before
reaching filters or the database layer.
"""

from __future__ import annotations

import html
import re
import unicodedata

from marketradar.app.scrapers.dataclasses import ScrapedProduct

# ── Currency aliases → ISO 4217 ─────────────────────────────────────
_CURRENCY_MAP: dict[str, str] = {
    "€": "EUR",
    "euro": "EUR",
    "eur": "EUR",
    "$": "USD",
    "usd": "USD",
    "£": "GBP",
    "gbp": "GBP",
    "chf": "CHF",
}


def normalize_product(product: ScrapedProduct) -> ScrapedProduct:
    """Return a **new** ScrapedProduct with all fields normalised.

    The original instance is not mutated.
    """
    return ScrapedProduct(
        external_id=_clean_text(product.external_id),
        name=_clean_text(product.name),
        url=product.url.strip(),
        seller_name=_clean_text(product.seller_name),
        price=_normalize_price(product.price),
        currency=_normalize_currency(product.currency),
        rating=_clamp_rating(product.rating),
        review_count=_positive_or_none(product.review_count),
        category=_clean_text(product.category),
        rank=_positive_or_none(product.rank),
        rank_category=_clean_text(product.rank_category),
        exact_sales=product.exact_sales,
        min_sales=product.min_sales,
        estimated_sales=product.estimated_sales,
        extra_data=product.extra_data,
        raw_item=product.raw_item,
    )


def normalize_products(products: list[ScrapedProduct]) -> list[ScrapedProduct]:
    """Normalise a list of products in one call."""
    return [normalize_product(p) for p in products]


# ── internal helpers ─────────────────────────────────────────────────

_MULTI_WS = re.compile(r"\s+")


def _clean_text(value: str) -> str:
    """Strip HTML entities, collapse whitespace, normalise unicode."""
    if not value:
        return ""
    text = html.unescape(value)
    text = unicodedata.normalize("NFC", text)
    text = _MULTI_WS.sub(" ", text).strip()
    return text


def _normalize_price(value: float | None) -> float | None:
    """Ensure price is a non-negative float or None."""
    if value is None:
        return None
    try:
        price = float(value)
        return round(price, 2) if price >= 0 else None
    except (TypeError, ValueError):
        return None


def _normalize_currency(value: str) -> str:
    """Map common currency strings to ISO 4217 codes."""
    if not value:
        return "EUR"
    key = value.strip().lower()
    return _CURRENCY_MAP.get(key, value.strip().upper())


def _clamp_rating(value: float | None) -> float | None:
    """Clamp rating to the 0.0–5.0 range."""
    if value is None:
        return None
    try:
        r = float(value)
        return round(max(0.0, min(5.0, r)), 1)
    except (TypeError, ValueError):
        return None


def _positive_or_none(value: int | None) -> int | None:
    """Return the value only if it is a positive integer."""
    if value is None:
        return None
    try:
        n = int(value)
        return n if n >= 0 else None
    except (TypeError, ValueError):
        return None
