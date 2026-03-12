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
    return 0.97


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


# ── Review-delta-based estimation ────────────────────────────────────

REVIEW_TO_SALE_RATE = 0.08  # 8 % of buyers leave a review


def estimate_sales_from_review_delta(
    review_count_delta: int,
    days_between: float,
) -> dict:
    """Estimate sales from the change in review count between two snapshots.

    Returns a dict with:
        period_sales  – estimated sales in the observed period
        monthly_sales – extrapolated to 30 days
        days_between  – the observation window used
    """
    if review_count_delta <= 0 or days_between <= 0:
        return None

    period_sales = round(review_count_delta / REVIEW_TO_SALE_RATE)
    monthly_sales = round(period_sales * (30 / days_between)) if days_between > 0 else period_sales

    return {
        "period_sales": period_sales,
        "monthly_sales": monthly_sales,
        "days_between": round(days_between, 2),
    }


def estimate_sales_for_product(product) -> int | None:
    """Estimate sales for a Product instance.

    Prefers delta-based estimation (review count change between last two
    snapshots) when available.  Falls back to the static total-review
    estimation for new products or when no delta exists.
    """
    from marketradar.app.models import ProductSnapshot

    # Try delta-based estimation from the two most recent snapshots
    latest_two = list(
        ProductSnapshot.objects.filter(product=product)
        .order_by("-captured_at")[:2]
    )

    if len(latest_two) == 2:
        current, previous = latest_two
        delta = (current.review_count or 0) - (previous.review_count or 0)
        days = (current.captured_at - previous.captured_at).total_seconds() / 86400

        if delta > 0 and days > 0:
            result = estimate_sales_from_review_delta(delta, days)
            if result:
                return result["monthly_sales"]

    # Fallback: static estimation from total review count
    return estimate_sales(
        review_count=product.review_count,
        rating=product.rating,
        category=product.category,
        product_name=product.name,
        first_seen_at=product.first_seen_at,
        last_seen_at=product.last_seen_at,
    )


# ── 30-day rolling average estimation ───────────────────────────────

def estimate_sales_30d_rolling(product) -> int | None:
    """Estimate monthly sales from review count changes over the last 30 days.

    Looks at all snapshots within the last 30 days (oldest to newest) and
    computes the total review delta over the full observation window.
    Extrapolates to 30 days.

    Returns None if fewer than 2 snapshots exist in the window or if no
    positive review growth occurred.
    """
    from marketradar.app.models import ProductSnapshot

    cutoff = timezone.now() - timedelta(days=30)

    snapshots = list(
        ProductSnapshot.objects.filter(
            product=product,
            captured_at__gte=cutoff,
        )
        .exclude(review_count__isnull=True)
        .order_by("captured_at")
        .values("review_count", "captured_at")
    )

    if len(snapshots) < 2:
        return None

    oldest = snapshots[0]
    newest = snapshots[-1]

    total_delta = newest["review_count"] - oldest["review_count"]
    days = (newest["captured_at"] - oldest["captured_at"]).total_seconds() / 86400

    if total_delta <= 0 or days <= 0:
        return None

    period_sales = total_delta / REVIEW_TO_SALE_RATE
    monthly_sales = round(period_sales * (30 / days))
    return max(1, monthly_sales)


# ── Combined intelligent estimation ─────────────────────────────────
#
# Combines ALL available sales data sources into a single best-guess
# estimate.  The idea is a confidence hierarchy:
#
#   exact_sales  (100% confident — scraped directly from platform)
#       ↓
#   min_sales    (high confidence — verified minimum, e.g. "1K+ bought")
#       ↓
#   estimated_sales_30d  (medium — 30-day rolling average from review deltas)
#       ↓
#   estimated_sales      (low-medium — 2-snapshot delta or static total reviews)
#
# Hard data always wins over estimates.  Among estimates, delta-based
# (real observed changes) beats static (total reviews ÷ rate).

# Multiplier applied to min_sales when it's the only source.
# "1000+ bought" typically means somewhat more than 1000, so we apply
# a conservative 30% uplift.
MIN_SALES_UPLIFT = 1.3


def estimate_sales_combined(product) -> int | None:
    """Produce a single best sales estimate by combining all available data.

    Decision tree (first match wins):

    1. exact_sales exists → trust it completely (e.g. eBay "423 sold")
    2. min_sales exists   → use as floor; if a 30d estimate is also available,
                            take the higher of the two. Otherwise apply a small
                            uplift factor (MIN_SALES_UPLIFT).
    3. estimated_sales_30d exists → use it (best estimate from real review changes),
                                    adjusted by rating plausibility.
    4. estimated_sales exists     → use it (2-snapshot delta or static fallback).
    5. Nothing available          → return None.

    The individual fields (exact_sales, min_sales, estimated_sales,
    estimated_sales_30d) remain unchanged — this is a read-only aggregation.
    """

    # ── Priority 1: exact sales from the platform ────────────────────
    # Example: eBay shows "423 sold" → most reliable, no estimation needed.
    if product.exact_sales is not None and product.exact_sales > 0:
        return product.exact_sales

    # ── Priority 2: verified minimum sales ───────────────────────────
    # Example: Amazon "1K+ bought in past month" → at least 1000, likely more.
    if product.min_sales is not None and product.min_sales > 0:
        floor = product.min_sales

        # If we also have a 30d estimate, take whichever is higher.
        # The min_sales is a guaranteed lower bound, so the 30d estimate
        # might be more accurate when it's above that floor.
        est_30d = product.estimated_sales_30d
        if est_30d is not None and est_30d > 0:
            return max(floor, est_30d)

        # No 30d estimate → apply conservative uplift.
        # "1000+" typically means 1000-1500, so ×1.3 is reasonable.
        return max(1, round(floor * MIN_SALES_UPLIFT))

    # ── Priority 3: 30-day rolling estimate from review deltas ───────
    # Based on real observed review_count changes over up to 30 days.
    # More reliable than a one-off snapshot because it averages over time.
    est_30d = product.estimated_sales_30d
    if est_30d is not None and est_30d > 0:
        # Apply rating plausibility adjustment:
        # Suspiciously high ratings (4.8+ with many reviews) suggest fake
        # reviews → deflate the estimate slightly.
        r_adj = _rating_adjustment(product.rating, product.review_count or 0)
        return max(1, round(est_30d * r_adj))

    # ── Priority 4: basic estimated_sales (delta or static) ─────────
    # Either from a 2-snapshot delta or the static review_count / 0.08.
    # Least accurate, but better than nothing.
    if product.estimated_sales is not None and product.estimated_sales > 0:
        return product.estimated_sales

    # ── Nothing available ────────────────────────────────────────────
    return None
