"""Template-based page views served as HTML."""

from django.shortcuts import render
from marketradar.app.models import AutomationProfile
from marketradar.app.models.platform import Platform
from marketradar.app.shared.keywords import MONITORING_KEYWORDS


def dashboard(request):
    return render(request, "app/dashboard.html", {"active_page": "dashboard"})


def platforms(request):
    return render(request, "app/platforms.html", {"active_page": "platforms"})


def products(request):
    return render(request, "app/products.html", {
        "active_page": "products",
    })


def keywords(request):
    """Keyword x Platform overview: shows keyword sidebar for configured platforms."""
    excluded_keys = {"ebay", "ebay_de", "google", "google_search"}
    all_platforms = Platform.objects.filter(is_active=True).exclude(scraper_key="").exclude(scraper_key__isnull=True)

    keyword_groups = []
    for platform in all_platforms:
        key = (platform.scraper_key or "").lower()
        if key != "google_shopping" and any(excluded in key for excluded in excluded_keys):
            continue
        keyword_groups.append({
            "platform_id": platform.id,
            "platform_name": platform.name,
            "platform_key": key,
            "keywords": MONITORING_KEYWORDS,
        })

    return render(request, "app/keywords.html", {
        "active_page": "keywords",
        "keyword_groups": keyword_groups,
    })


def scrape(request):
    scrape_mode = "automated" if request.GET.get("mode") == "automated" else "manual"
    platforms_with_scrapers = Platform.objects.filter(is_active=True, scraper_key__isnull=False).exclude(scraper_key="")
    return render(request, "app/scrape.html", {
        "active_page": "scrape",
        "platforms": platforms_with_scrapers,
        "scrape_mode": scrape_mode,
    })


def scrape_results(request):
    return render(request, "app/scrape_results.html", {"active_page": "scrape_results"})


def kpi_snapshots(request):
    return render(request, "app/kpi_snapshots.html", {"active_page": "kpi_snapshots"})


def product_explorer(request):
    return render(request, "app/product_explorer.html", {"active_page": "explorer"})


def product_detail(request, product_id):
    return render(request, "app/product_detail.html", {"active_page": "explorer", "product_id": product_id})


def product_group(request, canonical_id):
    """Product group profile page: all listings sharing one canonical_id."""
    return render(request, "app/product_group.html", {"active_page": "explorer", "canonical_id": canonical_id})


def automations(request):
    return render(request, "app/automations.html", {
        "active_page": "automations",
        "platforms": Platform.objects.filter(is_active=True).exclude(scraper_key="").exclude(scraper_key__isnull=True),
        "automation_count": AutomationProfile.objects.count(),
    })
