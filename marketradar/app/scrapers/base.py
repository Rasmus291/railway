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
        """Execute :meth:`scrape` and wrap the result in a ScrapeReport."""
        start = time.perf_counter()
        try:
            products = self.scrape(query)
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
