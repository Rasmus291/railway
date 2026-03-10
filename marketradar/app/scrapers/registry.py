from __future__ import annotations

import importlib
import logging
import pkgutil

from .base import BaseScraper

logger = logging.getLogger(__name__)


class ScraperRegistry:
    """Singleton registry that discovers and manages all scrapers."""

    _instance: ScraperRegistry | None = None
    _scrapers: dict[str, type[BaseScraper]]
    _discovered: bool

    def __new__(cls) -> ScraperRegistry:
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._scrapers = {}
            cls._instance._discovered = False
        return cls._instance

    # ------------------------------------------------------------------
    # public API
    # ------------------------------------------------------------------

    def register(self, key: str, cls: type[BaseScraper]) -> None:
        """Register a scraper class under *key*."""
        self._scrapers[key] = cls
        logger.debug("Registered scraper: %s -> %s", key, cls.__name__)

    def get(self, key: str) -> type[BaseScraper]:
        """Return the scraper **class** for *key*."""
        self.auto_discover()
        return self._scrapers[key]

    def get_instance(self, key: str) -> BaseScraper:
        """Return an **instance** of the scraper for *key*."""
        return self.get(key)()

    def list_all(self) -> dict[str, type[BaseScraper]]:
        """Return a dict of all registered scrapers."""
        self.auto_discover()
        return dict(self._scrapers)

    # ------------------------------------------------------------------
    # auto-discovery
    # ------------------------------------------------------------------

    def auto_discover(self) -> None:
        """Import every module inside ``marketradar.app.scrapers`` so that
        module-level ``register()`` calls run exactly once."""
        if self._discovered:
            return
        self._discovered = True

        package = importlib.import_module("marketradar.app.scrapers")
        for _importer, module_name, _ispkg in pkgutil.iter_modules(
            package.__path__, package.__name__ + "."
        ):
            try:
                importlib.import_module(module_name)
            except Exception:
                logger.exception("Failed to import scraper module %s", module_name)


# Module-level convenience instance
registry = ScraperRegistry()
