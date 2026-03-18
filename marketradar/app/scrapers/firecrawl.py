from __future__ import annotations

from urllib.parse import urlparse

from django.conf import settings

from .dataclasses import ScrapedProduct
from .registry import registry
from .serpapi_base import SerpApiBaseScraper


class FirecrawlSiteScraper(SerpApiBaseScraper):
    """Scrape a target URL via Firecrawl and enrich product discovery via SerpApi."""

    SCRAPER_KEY = "firecrawl_site"
    SCRAPER_NAME = "Firecrawl Site + SerpApi"
    ENGINE = "google_shopping"

    def scrape(self, query: str, target_url: str = "") -> list[ScrapedProduct]:
        if not query:
            raise ValueError("keyword/query is required for firecrawl_site scraper.")
        if not target_url:
            raise ValueError("target_url is required for firecrawl_site scraper.")

        page_markdown = self._firecrawl_markdown(target_url)
        site_host = _host_from_url(target_url)
        search_query = self._build_search_query(query, site_host, page_markdown)

        items = self._search_all_pages(
            {"q": search_query, "gl": "de", "hl": "de"},
            results_key="shopping_results",
        )

        products: list[ScrapedProduct] = []
        for item in items:
            price = _safe_float(item.get("extracted_price"))
            if price is not None and price <= 0:
                price = None

            products.append(
                ScrapedProduct(
                    external_id=str(item.get("product_id", item.get("position", ""))),
                    name=item.get("title", ""),
                    url=item.get("link", ""),
                    price=price,
                    currency=item.get("currency", "EUR"),
                    rating=_safe_float(item.get("rating")),
                    review_count=_safe_int(item.get("reviews")),
                    category=item.get("snippet", ""),
                    rank=_safe_int(item.get("position")),
                    rank_category="Firecrawl + Google Shopping",
                    extra_data={
                        "target_url": target_url,
                        "target_host": site_host,
                        "source": item.get("source", ""),
                        "thumbnail": item.get("thumbnail", ""),
                    },
                    raw_item=item,
                )
            )
        return products

    def _firecrawl_markdown(self, target_url: str) -> str:
        from firecrawl import FirecrawlApp

        api_key = getattr(settings, "FIRECRAWL_API_KEY", "")
        if not api_key:
            raise ValueError("FIRECRAWL_API_KEY is not configured in Django settings.")

        app = FirecrawlApp(api_key=api_key)
        result = app.scrape_url(target_url, params={"formats": ["markdown"]})
        if isinstance(result, dict):
            return result.get("markdown", "")
        return getattr(result, "markdown", "") or ""

    def _build_search_query(self, keyword: str, host: str, markdown: str) -> str:
        # Keep query deterministic: user keyword + host restriction + lightweight context.
        context = (markdown or "").strip().replace("\n", " ")[:140]
        if context:
            return f"{keyword} site:{host} {context}"
        return f"{keyword} site:{host}"


def _host_from_url(url: str) -> str:
    parsed = urlparse(url)
    if not parsed.netloc:
        raise ValueError("target_url must be a valid absolute URL.")
    return parsed.netloc


def _safe_float(value) -> float | None:
    try:
        return float(value) if value is not None else None
    except (TypeError, ValueError):
        return None


def _safe_int(value) -> int | None:
    try:
        return int(value) if value is not None else None
    except (TypeError, ValueError):
        return None


registry.register(FirecrawlSiteScraper.SCRAPER_KEY, FirecrawlSiteScraper)
