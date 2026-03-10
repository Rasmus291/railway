from __future__ import annotations

import abc

from django.conf import settings

from .base import BaseScraper


class SerpApiBaseScraper(BaseScraper, abc.ABC):
    """Base class for scrapers that use the SerpApi service."""

    ENGINE: str = ""

    def _search(self, params: dict) -> dict:
        """Execute a SerpApi search and return the raw JSON response dict.

        Requires ``google-search-results`` to be installed and
        ``SERPAPI_KEY`` to be set in Django settings.
        """
        try:
            from serpapi import GoogleSearch  # type: ignore[import-untyped]
        except ImportError as exc:
            raise ImportError(
                "Install the 'google-search-results' package to use SerpApi scrapers."
            ) from exc

        api_key = getattr(settings, "SERPAPI_KEY", "")
        if not api_key:
            raise ValueError("SERPAPI_KEY is not configured in Django settings.")

        params.setdefault("engine", self.ENGINE)
        params["api_key"] = api_key

        search = GoogleSearch(params)
        return search.get_dict()
