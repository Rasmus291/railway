"""
╔══════════════════════════════════════════════════════════════════╗
║  DEBUG PANEL — DELETE THIS ENTIRE FILE BEFORE PRODUCTION        ║
║  This view is for development diagnostics only.                 ║
║  To fully remove:                                               ║
║    1. Delete this file (views/debug_panel.py)                   ║
║    2. Delete templates/app/debug_panel.html                     ║
║    3. Remove lines marked # DEBUG-PANEL in:                     ║
║       - views/__init__.py                                       ║
║       - marketradar/urls.py                                     ║
║       - templates/app/base.html                                 ║
╚══════════════════════════════════════════════════════════════════╝
"""

from __future__ import annotations

from django.conf import settings
from django.db.models import Avg, Count, Min, Max, Sum
from django.shortcuts import render
from django.utils import timezone
from rest_framework.decorators import api_view
from rest_framework.response import Response

from marketradar.app.models import Competitor, Product, RawScrapeData, ScrapeResult, KPISnapshot
from marketradar.app.scrapers.registry import registry
from marketradar.app.shared.filters import _filters as registered_filters


# ------------------------------------------------------------------
# HTML page view
# ------------------------------------------------------------------

def debug_panel_page(request):
    """Render the debug/admin panel page."""
    return render(request, "app/debug_panel.html", {"active_page": "debug_panel"})


# ------------------------------------------------------------------
# JSON API endpoint (feeds the template via fetch)
# ------------------------------------------------------------------

@api_view(["GET"])
def debug_panel_api(request):
    """Return all diagnostic data for the debug panel in one payload."""

    # ── 1. Registered scrapers ──────────────────────────────────────
    all_scrapers = registry.list_all()
    scrapers_info = []
    for key, cls in all_scrapers.items():
        # Check if any active competitor uses this scraper
        active_competitors = list(
            Competitor.objects.filter(is_active=True, scraper_key=key)
            .values_list("name", flat=True)
        )
        total_scrapes = ScrapeResult.objects.filter(
            competitor__scraper_key=key
        ).count()
        successful = ScrapeResult.objects.filter(
            competitor__scraper_key=key, status="success"
        ).count()
        failed = ScrapeResult.objects.filter(
            competitor__scraper_key=key, status="failed"
        ).count()
        last_scrape = ScrapeResult.objects.filter(
            competitor__scraper_key=key
        ).order_by("-scraped_at").first()

        scrapers_info.append({
            "key": key,
            "name": cls.SCRAPER_NAME,
            "class": f"{cls.__module__}.{cls.__qualname__}",
            "is_serpapi": hasattr(cls, "ENGINE"),
            "engine": getattr(cls, "ENGINE", ""),
            "active_competitors": active_competitors,
            "total_scrapes": total_scrapes,
            "successful_scrapes": successful,
            "failed_scrapes": failed,
            "success_rate": round(successful / total_scrapes * 100, 1) if total_scrapes else None,
            "last_scrape_at": last_scrape.scraped_at.isoformat() if last_scrape else None,
            "last_scrape_status": last_scrape.status if last_scrape else None,
        })

    # ── 2. Pipeline configuration ───────────────────────────────────
    pipeline_info = {
        "normalizer": "marketradar.app.shared.normalizer",
        "filters": [name for name, _fn in registered_filters],
        "categorizer": "marketradar.app.shared.categorizer",
    }

    # ── 3. Data overview ────────────────────────────────────────────
    total_products = Product.objects.count()
    total_raw = RawScrapeData.objects.count()
    total_scrapes = ScrapeResult.objects.count()
    total_kpi_snapshots = KPISnapshot.objects.count()

    products_by_competitor = list(
        Product.objects.values("competitor__name")
        .annotate(count=Count("id"))
        .order_by("-count")
    )
    scrapes_by_status = list(
        ScrapeResult.objects.values("status")
        .annotate(count=Count("id"))
    )

    price_stats = Product.objects.aggregate(
        avg_price=Avg("price"),
        min_price=Min("price"),
        max_price=Max("price"),
        total_reviews=Sum("review_count"),
        avg_rating=Avg("rating"),
    )

    # ── 4. Recent scrape results (last 20) ──────────────────────────
    recent_scrapes = list(
        ScrapeResult.objects.select_related("competitor")
        .order_by("-scraped_at")[:20]
        .values(
            "id", "competitor__name", "status", "products_found",
            "products_new", "products_updated", "duration_seconds",
            "error_message", "scraped_at",
        )
    )
    for s in recent_scrapes:
        if s["scraped_at"]:
            s["scraped_at"] = s["scraped_at"].isoformat()

    # ── 5. Scraped data fields (sample from most recent raw data) ───
    data_sample = {}
    sample_raw = RawScrapeData.objects.order_by("-scraped_at").first()
    if sample_raw:
        data_sample = {
            "external_id": sample_raw.external_id,
            "raw_fields": sorted(sample_raw.raw_data.keys()) if isinstance(sample_raw.raw_data, dict) else [],
            "raw_data_preview": sample_raw.raw_data,
        }

    # ── 6. ScrapedProduct dataclass fields ──────────────────────────
    from marketradar.app.scrapers.dataclasses import ScrapedProduct
    import dataclasses
    scraped_product_fields = []
    for f in dataclasses.fields(ScrapedProduct):
        if f.default is not dataclasses.MISSING:
            default_val = str(f.default)
        elif f.default_factory is not dataclasses.MISSING:
            default_val = f"{f.default_factory.__name__}()"
        else:
            default_val = "required"
        scraped_product_fields.append(
            {"name": f.name, "type": str(f.type), "default": default_val}
        )

    # ── 7. Django settings (safe subset) ────────────────────────────
    config = {
        "DEBUG": settings.DEBUG,
        "SCRAPER_MAX_RETRIES": getattr(settings, "SCRAPER_MAX_RETRIES", 3),
        "SCRAPER_RETRY_DELAY": getattr(settings, "SCRAPER_RETRY_DELAY", 2.0),
        "SCRAPER_RATE_LIMIT_SECONDS": getattr(settings, "SCRAPER_RATE_LIMIT_SECONDS", 1.0),
        "SCRAPER_MAX_PAGES": getattr(settings, "SCRAPER_MAX_PAGES", 10),
        "DATABASE_ENGINE": settings.DATABASES["default"]["ENGINE"],
    }

    # ── 8. Competitors overview ─────────────────────────────────────
    competitors = list(
        Competitor.objects.annotate(
            product_count=Count("products", distinct=True),
            scrape_count=Count("scrape_results", distinct=True),
        ).values(
            "id", "name", "scraper_key", "is_active",
            "website_url", "product_count", "scrape_count",
        )
    )

    return Response({
        "scrapers": scrapers_info,
        "pipeline": pipeline_info,
        "data_overview": {
            "total_products": total_products,
            "total_raw_records": total_raw,
            "total_scrapes": total_scrapes,
            "total_kpi_snapshots": total_kpi_snapshots,
            "products_by_competitor": products_by_competitor,
            "scrapes_by_status": scrapes_by_status,
            "price_stats": price_stats,
        },
        "recent_scrapes": recent_scrapes,
        "data_sample": data_sample,
        "scraped_product_fields": scraped_product_fields,
        "config": config,
        "competitors": competitors,
    })
