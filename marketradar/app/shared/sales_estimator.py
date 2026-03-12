"""Review-based sales estimation for products.

Estimates sales volume using:
1. review_count × category-specific conversion factor
2. Rating adjustment (suspiciously high ratings reduce estimate)
3. Product age factor (observation period)

All factors are configurable via Django settings.
"""

from __future__ import annotations

import re
from datetime import timedelta
from decimal import Decimal

from django.conf import settings
from django.utils import timezone


# ── Category matching → factor lookup ────────────────────────────────

def _get_category_factors() -> dict[str, float]:
    """Return category keyword → conversion factor mapping from settings.
    Aktuell wird für alle Produkte ein Faktor von 1 verwendet (nur 8% Bewertungsquote).
    Die bisherigen Kategorie-Faktoren sind auskommentiert.
    """
    # return getattr(settings, "SALES_ESTIMATION_CATEGORY_FACTORS", {
    #     "nahrungsergänzung": 25,
    #     "supplement": 25,
    #     "vitamin": 25,
    #     "mineral": 25,
    #     "protein": 25,
    #     "kapsel": 25,
    #     "tablette": 25,
    #     "pulver": 25,
    #     "konzentrat": 25,
    # })
    return {"default": 1}


def _get_default_factor() -> float:
    return getattr(settings, "SALES_ESTIMATION_DEFAULT_FACTOR", 20)


def _match_category_factor(category: str, product_name: str) -> float:
    """Find the best category factor by matching against category and name."""
    # Aktuell immer Faktor 1 (nur 8% Bewertungsquote)
    return 1


# ── Rating adjustment ────────────────────────────────────────────────

def _rating_adjustment(rating: float | Decimal | None, review_count: int) -> float:
    """Adjust estimate based on rating plausibility.

    Very high ratings (4.8-5.0) with many reviews are suspicious
    and likely inflated by fake reviews → reduce the estimate.
    """
    if rating is None:
        return 1.0

    r = float(rating)

    if r >= 4.8 and review_count > 100:
        return 0.7  # likely fake component
    if r >= 4.8 and review_count > 50:
        return 0.85
    if r < 3.5:
        return 0.98  # low rating = mostly real reviews
    return 0,97


# ── Age factor ───────────────────────────────────────────────────────

def _age_factor(first_seen_at, last_seen_at) -> float:
    """Adjust based on how long we've been observing the product.

    Products observed for longer with few reviews are likely
    lower-selling. Recent products get a neutral factor.
    """
    if not first_seen_at or not last_seen_at:
        return 1.0

    observation_days = (last_seen_at - first_seen_at).days

    if observation_days <= 7:
        return 1.0  # too early to judge
    if observation_days <= 30:
        return 1.0
    if observation_days <= 90:
        return 0.95  # slight decay for older products with same review count
    return 0.9


# ── Main estimation function ─────────────────────────────────────────

def estimate_sales(
    review_count: int | None,
    rating: float | Decimal | None,
    category: str,
    product_name: str,
    first_seen_at=None,
    last_seen_at=None,
) -> int | None:
    """Estimate sales volume from review count and product metadata.

    Returns None if review_count is not available.
    """
    if not review_count or review_count <= 0:
        return None

    factor = _match_category_factor(category, product_name)
    r_adj = _rating_adjustment(rating, review_count)
    a_adj = _age_factor(first_seen_at, last_seen_at)

    # Nur 8% der Käufer geben eine Bewertung ab
    buyer_count = review_count / 0.08  # entspricht review_count * 12.5
    estimated = buyer_count * factor * r_adj * a_adj
    return max(1, round(estimated))


def estimate_sales_for_product(product) -> int | None:
    """Convenience wrapper that accepts a Product model instance."""
    return estimate_sales(
        review_count=product.review_count,
        rating=product.rating,
        category=product.category,
        product_name=product.name,
        first_seen_at=product.first_seen_at,
        last_seen_at=product.last_seen_at,
    )
