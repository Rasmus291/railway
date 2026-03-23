from __future__ import annotations

import abc
import logging
import threading
import time

from django.conf import settings

from .base import BaseScraper

logger = logging.getLogger(__name__)


class SerpApiBaseScraper(BaseScraper, abc.ABC):
    """Base class for scrapers that use the SerpApi service.

    Built-in features:
    * **Retry with exponential back-off** — configurable via Django settings
      ``SCRAPER_MAX_RETRIES`` (default 3) and ``SCRAPER_RETRY_DELAY``
      (default 2 s, doubles each attempt).
    * **Rate-limiting** — ensures at least ``SCRAPER_RATE_LIMIT_SECONDS``
      (default 1.0 s) between consecutive SerpApi calls process-wide.
    """

    ENGINE: str = ""
    MAX_PAGES: int = 10  # maximum pages to fetch per scrape
    _request_max_pages: int | None = None
    _credits_used: int = 0  # tracks API credits consumed during this scrape run
    _credit_breakdown: dict = {}  # e.g. {"Suche": 5, "Enrichment": 48}
    _pages_scraped: int = 0  # tracks pages fetched during this scrape run

    # ── class-level rate-limiter state (shared by all SerpApi scrapers) ──
    _rate_lock = threading.Lock()
    _last_call_ts: float = 0.0

    # ── configurable defaults ────────────────────────────────────────────
    def _max_pages(self) -> int:
        if self._request_max_pages is not None:
            return self._request_max_pages
        return int(getattr(settings, "SCRAPER_MAX_PAGES", 10))

    def set_max_pages(self, max_pages) -> None:
        """Set per-request pagination limit; accepts int-like values or 'all'.

        'all' means: fetch until no more results are returned (no cap).
        """
        if max_pages in (None, ""):
            self._request_max_pages = None
            return

        if isinstance(max_pages, str) and max_pages.strip().lower() == "all":
            import sys
            self._request_max_pages = sys.maxsize
            return

        value = int(max_pages)
        if value < 1:
            raise ValueError("max_pages must be >= 1")
        self._request_max_pages = value

    @staticmethod
    def _max_retries() -> int:
        return int(getattr(settings, "SCRAPER_MAX_RETRIES", 3))

    @staticmethod
    def _retry_delay() -> float:
        return float(getattr(settings, "SCRAPER_RETRY_DELAY", 2.0))

    @staticmethod
    def _rate_limit() -> float:
        return float(getattr(settings, "SCRAPER_RATE_LIMIT_SECONDS", 1.0))

    # ── rate-limiting ────────────────────────────────────────────────────
    @classmethod
    def _wait_for_rate_limit(cls) -> None:
        """Block until rate-limit window has passed since the last call."""
        min_interval = cls._rate_limit()
        if min_interval <= 0:
            return
        with cls._rate_lock:
            now = time.monotonic()
            elapsed = now - cls._last_call_ts
            if elapsed < min_interval:
                wait = min_interval - elapsed
                logger.debug("Rate-limit: waiting %.2f s before next SerpApi call", wait)
                time.sleep(wait)
            cls._last_call_ts = time.monotonic()

    # ── search with retry ────────────────────────────────────────────────
    def _search(self, params: dict, credit_type: str = "Suche") -> dict:
        """Execute a SerpApi search with retry + rate-limiting.

        *credit_type* labels what this API call is for in the breakdown
        (e.g. ``"Suche"``, ``"Enrichment"``, ``"Beschreibung"``).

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

        max_retries = self._max_retries()
        delay = self._retry_delay()
        last_exc: Exception | None = None

        for attempt in range(1, max_retries + 1):
            self._wait_for_rate_limit()
            try:
                search = GoogleSearch(params)
                result = search.get_dict()

                # SerpApi returns an "error" key on quota / auth failures
                if "error" in result:
                    raise RuntimeError(f"SerpApi error: {result['error']}")

                self._credits_used += 1
                self._credit_breakdown[credit_type] = self._credit_breakdown.get(credit_type, 0) + 1
                logger.info(
                    "SerpApi call succeeded (attempt %d/%d, engine=%s)",
                    attempt, max_retries, self.ENGINE,
                )
                return result

            except Exception as exc:
                last_exc = exc
                if attempt < max_retries:
                    logger.warning(
                        "SerpApi call failed (attempt %d/%d): %s — retrying in %.1f s",
                        attempt, max_retries, exc, delay,
                    )
                    time.sleep(delay)
                    delay *= 2  # exponential back-off
                else:
                    logger.error(
                        "SerpApi call failed after %d attempts: %s",
                        max_retries, exc,
                    )

        # Should not happen, but guard against it
        raise last_exc  # type: ignore[misc]

    def _search_all_pages(
        self,
        params: dict,
        results_key: str,
        extra_results_keys: list[str] | None = None,
    ) -> list[dict]:
        """Fetch all pages of results from SerpApi.

        Automatically paginates through all available pages using the
        ``serpapi_pagination`` metadata returned by SerpApi.
        Returns a flat list of raw result dicts from *results_key*
        (and optionally from *extra_results_keys* such as ``"ads"``).
        """
        all_items: list[dict] = []
        page = 0
        max_pages = self._max_pages()
        self._pages_scraped = 0

        while page < max_pages:
            raw = self._search(params)
            items = raw.get(results_key, [])

            # Also collect items from extra keys (e.g. ads)
            extra_items: list[dict] = []
            for key in extra_results_keys or []:
                for item in raw.get(key, []):
                    item["_source_key"] = key  # tag origin
                    extra_items.append(item)

            if not items and not extra_items:
                break

            # Assign position across pages if not set
            offset = len(all_items)
            for i, item in enumerate(items):
                if "position" not in item:
                    item["position"] = offset + i + 1
            all_items.extend(items)

            # Append extra items (ads etc.) with offset positions
            offset = len(all_items)
            for i, item in enumerate(extra_items):
                if "position" not in item:
                    item["position"] = offset + i + 1
                item.setdefault("_is_ad", True)
            all_items.extend(extra_items)

            logger.info(
                "Page %d: got %d items (total so far: %d, engine=%s)",
                page + 1, len(items), len(all_items), self.ENGINE,
            )
            self._pages_scraped = page + 1

            # Check for next page
            pagination = raw.get("serpapi_pagination", {})
            next_offset = pagination.get("next_page_token") or pagination.get("next")
            if not next_offset:
                # Try numeric offset approach
                current_start = params.get("start", params.get("page", 0))
                page_size = len(items)
                if page_size == 0:
                    break
                next_start = int(current_start or 0) + page_size
                # If we got fewer items than expected, likely last page
                if len(items) < 10:
                    break
                if "start" in params or self.ENGINE == "google_shopping":
                    params["start"] = next_start
                elif "page" in params or self.ENGINE == "amazon":
                    params["page"] = int(params.get("page", 1)) + 1
                else:
                    params["start"] = next_start
            else:
                # Parse next page URL params
                if isinstance(next_offset, str) and "://" in next_offset:
                    from urllib.parse import urlparse, parse_qs
                    parsed = parse_qs(urlparse(next_offset).query)
                    for key, val in parsed.items():
                        if key != "api_key":
                            params[key] = val[0]
                else:
                    params["start"] = next_offset

            page += 1

        logger.info(
            "Pagination complete: %d total items across %d pages (engine=%s)",
            len(all_items), page + 1, self.ENGINE,
        )
        return all_items
