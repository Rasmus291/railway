from .viewsets import CompetitorViewSet, ProductViewSet, ScrapeResultViewSet, KPISnapshotViewSet
from .api import (
    trigger_scrape,
    trigger_scrape_async,
    available_scrapers,
    kpis,
    kpi_comparison,
    health,
)
from .pages import (
    dashboard,
    competitors,
    products,
    scrape,
    scrape_results,
    kpi_snapshots,
)
from .debug_panel import debug_panel_page, debug_panel_api  # DEBUG-PANEL — remove before production

__all__ = [
    "CompetitorViewSet",
    "ProductViewSet",
    "ScrapeResultViewSet",
    "KPISnapshotViewSet",
    "trigger_scrape",
    "trigger_scrape_async",
    "available_scrapers",
    "kpis",
    "kpi_comparison",
    "health",
    "dashboard",
    "competitors",
    "products",
    "scrape",
    "scrape_results",
    "kpi_snapshots",
    "debug_panel_page",  # DEBUG-PANEL — remove before production
    "debug_panel_api",   # DEBUG-PANEL — remove before production
]
