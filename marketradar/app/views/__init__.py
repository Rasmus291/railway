from .viewsets import PlatformViewSet, ProductViewSet, ProductSnapshotViewSet, ScrapeResultViewSet, KPISnapshotViewSet
from .api import (
    trigger_scrape,
    trigger_scrape_async,
    available_scrapers,
    kpis,
    kpi_comparison,
    health,
    serpapi_account,
    quick_scrape,
    add_website,
    keyword_rank_history,
    product_group_profile,
    product_groups_list,
)
from .pages import (
    dashboard,
    platforms,
    products,
    keywords,
    scrape,
    scrape_results,
    kpi_snapshots,
    product_explorer,
    product_detail,
    product_group,
)
from .debug_panel import debug_panel_page, debug_panel_api  # DEBUG-PANEL — remove before production

__all__ = [
    "PlatformViewSet",
    "ProductViewSet",
    "ProductSnapshotViewSet",
    "ScrapeResultViewSet",
    "KPISnapshotViewSet",
    "trigger_scrape",
    "trigger_scrape_async",
    "available_scrapers",
    "kpis",
    "kpi_comparison",
    "health",
    "serpapi_account",
    "quick_scrape",
    "add_website",
    "keyword_rank_history",
    "product_group_profile",
    "product_groups_list",
    "dashboard",
    "platforms",
    "products",
    "scrape",
    "scrape_results",
    "kpi_snapshots",
    "product_explorer",
    "product_detail",
    "product_group",
    "debug_panel_page",  # DEBUG-PANEL — remove before production
    "debug_panel_api",   # DEBUG-PANEL — remove before production
]
