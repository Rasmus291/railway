"""Template-based page views served as HTML."""

from django.shortcuts import render


def dashboard(request):
    return render(request, "app/dashboard.html", {"active_page": "dashboard"})


def competitors(request):
    return render(request, "app/competitors.html", {"active_page": "competitors"})


def products(request):
    return render(request, "app/products.html", {"active_page": "products"})


def scrape(request):
    return render(request, "app/scrape.html", {"active_page": "scrape"})


def scrape_results(request):
    return render(request, "app/scrape_results.html", {"active_page": "scrape_results"})


def kpi_snapshots(request):
    return render(request, "app/kpi_snapshots.html", {"active_page": "kpi_snapshots"})
