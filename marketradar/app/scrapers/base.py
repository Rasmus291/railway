from __future__ import annotations

import abc
import inspect
import time
import logging

from .dataclasses import ScrapedProduct, ScrapeReport

logger = logging.getLogger(__name__)


class BaseScraper(abc.ABC):
    """Abstract base class every scraper must extend."""

    SCRAPER_KEY: str = ""
    SCRAPER_NAME: str = ""

    @abc.abstractmethod
    def scrape(self, query: str, **kwargs) -> list[ScrapedProduct]:
        """Return a list of ScrapedProduct for the given *query*."""
        ...

    def run(self, query: str, **kwargs) -> tuple[list[ScrapedProduct], ScrapeReport]:
        """Execute :meth:`scrape`, normalise, filter, and wrap in a ScrapeReport."""
        from marketradar.app.shared.normalizer import normalize_products
        from marketradar.app.shared.filters import apply_filters
        from marketradar.app.shared.categorizer import categorize_products

        start = time.perf_counter()
        # Reset credit counter for this run
        if hasattr(self, '_credits_used'):
            self._credits_used = 0
            self._credit_breakdown = {}
        try:
            raw_products = self._invoke_scrape(query, **kwargs)
            products = categorize_products(apply_filters(normalize_products(raw_products)))
            duration = time.perf_counter() - start
            report = ScrapeReport(
                products_found=len(products),
                duration_seconds=round(duration, 3),
                credits_used=getattr(self, '_credits_used', 0),
                credit_breakdown=dict(getattr(self, '_credit_breakdown', {})),
                pages_scraped=getattr(self, '_pages_scraped', 0),
                success=True,
            )
            return products, report
        except Exception as exc:
            duration = time.perf_counter() - start
            logger.exception("Scraper %s failed: %s", self.SCRAPER_KEY, exc)
            report = ScrapeReport(
                duration_seconds=round(duration, 3),
                credits_used=getattr(self, '_credits_used', 0),
                credit_breakdown=dict(getattr(self, '_credit_breakdown', {})),
                pages_scraped=getattr(self, '_pages_scraped', 0),
                error_message=str(exc),
                success=False,
            )
            return [], report

    def _invoke_scrape(self, query: str, **kwargs) -> list[ScrapedProduct]:
        """Call scrape() while only passing kwargs accepted by the scraper signature."""
        if not kwargs:
            return self.scrape(query)

        signature = inspect.signature(self.scrape)
        accepted_kwargs = {
            key: value
            for key, value in kwargs.items()
            if key in signature.parameters and value not in (None, "")
        }
        if accepted_kwargs:
            return self.scrape(query, **accepted_kwargs)
        return self.scrape(query)
