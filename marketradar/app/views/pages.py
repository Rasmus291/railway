"""Template-based page views served as HTML."""

from django.shortcuts import render
from marketradar.app.models.platform import Platform


def dashboard(request):
    return render(request, "app/dashboard.html", {"active_page": "dashboard"})


def platforms(request):
    return render(request, "app/platforms.html", {"active_page": "platforms"})


def products(request):
    return render(request, "app/products.html", {"active_page": "products"})


def scrape(request):
    platforms_with_scrapers = Platform.objects.filter(is_active=True, scraper_key__isnull=False).exclude(scraper_key="")
    return render(request, "app/scrape.html", {"active_page": "scrape", "platforms": platforms_with_scrapers})


def scrape_results(request):
    return render(request, "app/scrape_results.html", {"active_page": "scrape_results"})


def kpi_snapshots(request):
    return render(request, "app/kpi_snapshots.html", {"active_page": "kpi_snapshots"})
