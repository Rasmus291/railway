from django.urls import path, include
from rest_framework.routers import DefaultRouter

from .views import (
    AutomationProfileViewSet,
    PlatformViewSet,
    ProductViewSet,
    ProductSnapshotViewSet,
    ScrapeResultViewSet,
    KPISnapshotViewSet,
    trigger_scrape,
    trigger_scrape_async,
    available_scrapers,
    kpis,
    kpi_comparison,
    health,
    serpapi_account,
    firecrawl_account,
    api_keys_status,
    quick_scrape,
    add_website,
    keyword_rank_history,
    relevance_test,
    enrich_amazon_descriptions,
    product_group_profile,
    product_groups_list,
    dashboard_new_competitors,
    dashboard_rank_movers,
    dashboard_price_movers,
    watchlists_list,
    watchlist_create,
    watchlist_delete,
    watchlist_list,
    watchlist_toggle,
    watchlist_ids,
    scrape_credit_history,
    potential_matches,
    merge_canonical_ids,
)

router = DefaultRouter()
router.register(r"automation-profiles", AutomationProfileViewSet, basename="automationprofile")
router.register(r"platforms", PlatformViewSet, basename="platform")
router.register(r"products", ProductViewSet, basename="product")
router.register(r"product-snapshots", ProductSnapshotViewSet, basename="productsnapshot")
router.register(r"scrape-results", ScrapeResultViewSet, basename="scraperesult")
router.register(r"kpi-snapshots", KPISnapshotViewSet, basename="kpisnapshot")

urlpatterns = [
    path("", include(router.urls)),
    path("scrape/", trigger_scrape, name="trigger-scrape"),
    path("scrape/async/", trigger_scrape_async, name="trigger-scrape-async"),
    path("scrapers/", available_scrapers, name="available-scrapers"),
    path("kpis/", kpis, name="kpis"),
    path("kpis/comparison/", kpi_comparison, name="kpi-comparison"),
    path("health/", health, name="health"),
    path("serpapi-account/", serpapi_account, name="serpapi-account"),
    path("firecrawl-account/", firecrawl_account, name="firecrawl-account"),
    path("api-keys-status/", api_keys_status, name="api-keys-status"),
    path("quick-scrape/", quick_scrape, name="quick-scrape"),
    path("add-website/", add_website, name="add-website"),
    path("keyword-rank-history/", keyword_rank_history, name="keyword-rank-history"),
    path("relevance-test/", relevance_test, name="relevance-test"),
    path("enrich-amazon-descriptions/", enrich_amazon_descriptions, name="enrich-amazon-descriptions"),
    path("product-group/", product_group_profile, name="product-group-profile"),
    path("product-groups/", product_groups_list, name="product-groups-list"),
    path("dashboard/new-competitors/", dashboard_new_competitors, name="dashboard-new-competitors"),
    path("dashboard/rank-movers/", dashboard_rank_movers, name="dashboard-rank-movers"),
    path("dashboard/price-movers/", dashboard_price_movers, name="dashboard-price-movers"),
    path("watchlists/", watchlists_list, name="watchlists-list"),
    path("watchlists/create/", watchlist_create, name="watchlist-create"),
    path("watchlists/delete/", watchlist_delete, name="watchlist-delete"),
    path("watchlist/", watchlist_list, name="watchlist-list"),
    path("watchlist/toggle/", watchlist_toggle, name="watchlist-toggle"),
    path("watchlist/ids/", watchlist_ids, name="watchlist-ids"),
    path("scrape-credit-history/", scrape_credit_history, name="scrape-credit-history"),
    path("potential-matches/", potential_matches, name="potential-matches"),
    path("merge-canonical-ids/", merge_canonical_ids, name="merge-canonical-ids"),
]
