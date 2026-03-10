"""Shared deterministic filters — applied to normalised ScrapedProduct lists.

Filters are pure functions: (list[ScrapedProduct]) → list[ScrapedProduct].
New filters are registered via :func:`register_filter` and run automatically
for every data source when :func:`apply_filters` is called.
"""

from __future__ import annotations

import logging
from typing import Callable

from marketradar.app.scrapers.dataclasses import ScrapedProduct

logger = logging.getLogger(__name__)

# Type alias for a single filter function
FilterFunc = Callable[[list[ScrapedProduct]], list[ScrapedProduct]]

# ── Filter registry ──────────────────────────────────────────────────
_filters: list[tuple[str, FilterFunc]] = []


def register_filter(name: str, fn: FilterFunc) -> None:
    """Register a new filter function.

    Filters run in registration order.  Each receives the full product
    list and must return the (possibly reduced) list.
    """
    _filters.append((name, fn))
    logger.debug("Registered filter: %s", name)


def apply_filters(products: list[ScrapedProduct]) -> list[ScrapedProduct]:
    """Run every registered filter in order and return the surviving products."""
    result = list(products)
    for name, fn in _filters:
        before = len(result)
        result = fn(result)
        diff = before - len(result)
        if diff:
            logger.debug("Filter '%s' removed %d product(s)", name, diff)
    return result


# ── Built-in filters ────────────────────────────────────────────────

def _remove_unnamed(products: list[ScrapedProduct]) -> list[ScrapedProduct]:
    """Drop products without a name."""
    return [p for p in products if p.name.strip()]


def _remove_without_external_id(products: list[ScrapedProduct]) -> list[ScrapedProduct]:
    """Drop products without an external_id."""
    return [p for p in products if p.external_id.strip()]


def _remove_negative_price(products: list[ScrapedProduct]) -> list[ScrapedProduct]:
    """Drop products whose price is negative (None is OK — means unknown)."""
    return [p for p in products if p.price is None or p.price >= 0]


def _deduplicate_by_external_id(products: list[ScrapedProduct]) -> list[ScrapedProduct]:
    """Keep only the first occurrence of each external_id."""
    seen: set[str] = set()
    unique: list[ScrapedProduct] = []
    for p in products:
        if p.external_id not in seen:
            seen.add(p.external_id)
            unique.append(p)
    return unique


# ── Register built-ins ───────────────────────────────────────────────
register_filter("remove_unnamed", _remove_unnamed)
register_filter("remove_without_external_id", _remove_without_external_id)
register_filter("remove_negative_price", _remove_negative_price)
register_filter("deduplicate_by_external_id", _deduplicate_by_external_id)
