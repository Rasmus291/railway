from __future__ import annotations

import abc
import time
import logging

from .dataclasses import ScrapedProduct, ScrapeReport

logger = logging.getLogger(__name__)


class BaseScraper(abc.ABC):
    """Abstract base class every scraper must extend."""

    SCRAPER_KEY: str = ""
    SCRAPER_NAME: str = ""

    @abc.abstractmethod
    def scrape(self, query: str) -> list[ScrapedProduct]:
        """Return a list of ScrapedProduct for the given *query*."""
        ...

    def run(self, query: str) -> tuple[list[ScrapedProduct], ScrapeReport]:
        """Execute :meth:`scrape`, normalise, filter, and wrap in a ScrapeReport."""
        from marketradar.app.shared.normalizer import normalize_products
        from marketradar.app.shared.filters import apply_filters
        from marketradar.app.shared.categorizer import categorize_products

        start = time.perf_counter()
        try:
            raw_products = self.scrape(query)
            products = categorize_products(apply_filters(normalize_products(raw_products)))
            duration = time.perf_counter() - start
            report = ScrapeReport(
                products_found=len(products),
                duration_seconds=round(duration, 3),
                success=True,
            )
            return products, report
        except Exception as exc:
            duration = time.perf_counter() - start
            logger.exception("Scraper %s failed: %s", self.SCRAPER_KEY, exc)
            report = ScrapeReport(
                duration_seconds=round(duration, 3),
                error_message=str(exc),
                success=False,
            )
            return [], report
