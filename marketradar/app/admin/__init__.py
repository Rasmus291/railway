from django.contrib import admin

from marketradar.app.models import Competitor, Product, ScrapeResult, KPISnapshot


@admin.register(Competitor)
class CompetitorAdmin(admin.ModelAdmin):
    list_display = ["name", "scraper_key", "is_active", "created_at"]
    list_filter = ["is_active"]
    search_fields = ["name"]


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    list_display = ["name", "competitor", "price", "currency", "rating", "last_seen_at"]
    list_filter = ["competitor", "currency", "category"]
    search_fields = ["name", "external_id"]


@admin.register(ScrapeResult)
class ScrapeResultAdmin(admin.ModelAdmin):
    list_display = [
        "competitor",
        "status",
        "products_found",
        "products_new",
        "products_updated",
        "duration_seconds",
        "scraped_at",
    ]
    list_filter = ["status", "competitor"]


@admin.register(KPISnapshot)
class KPISnapshotAdmin(admin.ModelAdmin):
    list_display = [
        "competitor",
        "product_count",
        "avg_price",
        "avg_rating",
        "total_reviews",
        "captured_at",
    ]
    list_filter = ["competitor"]
    readonly_fields = [
        "competitor",
        "product_count",
        "avg_price",
        "min_price",
        "max_price",
        "avg_rating",
        "total_reviews",
        "scrape_result",
        "captured_at",
    ]
