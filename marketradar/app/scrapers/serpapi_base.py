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

    # ── class-level rate-limiter state (shared by all SerpApi scrapers) ──
    _rate_lock = threading.Lock()
    _last_call_ts: float = 0.0

    # ── configurable defaults ────────────────────────────────────────────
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
    def _search(self, params: dict) -> dict:
        """Execute a SerpApi search with retry + rate-limiting.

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
