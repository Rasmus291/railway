from django.contrib import admin

from marketradar.app.models import Brand, Platform, Product, ProductSnapshot, ScrapeResult, KPISnapshot


@admin.register(Brand)
class BrandAdmin(admin.ModelAdmin):
    list_display = ["name", "created_at"]
    search_fields = ["name"]


@admin.register(Platform)
class PlatformAdmin(admin.ModelAdmin):
    list_display = ["name", "scraper_key", "is_active", "created_at"]
    list_filter = ["is_active"]
    search_fields = ["name"]


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    list_display = ["name", "platform", "brand", "seller_name", "price", "currency", "rating", "last_seen_at"]
    list_filter = ["platform", "currency", "category", "brand"]
    search_fields = ["name", "external_id", "seller_name"]


@admin.register(ProductSnapshot)
class ProductSnapshotAdmin(admin.ModelAdmin):
    list_display = [
        "product",
        "is_new",
        "price",
        "price_changed",
        "price_delta",
        "rank",
        "rank_changed",
        "rank_delta",
        "captured_at",
    ]
    list_filter = ["is_new", "price_changed", "rank_changed", "rating_changed"]
    search_fields = ["product__name"]
    raw_id_fields = ["product", "scrape_result"]


@admin.register(ScrapeResult)
class ScrapeResultAdmin(admin.ModelAdmin):
    list_display = [
        "platform",
        "status",
        "products_found",
        "products_new",
        "products_updated",
        "duration_seconds",
        "scraped_at",
    ]
    list_filter = ["status", "platform"]


@admin.register(KPISnapshot)
class KPISnapshotAdmin(admin.ModelAdmin):
    list_display = [
        "platform",
        "product_count",
        "avg_price",
        "avg_rating",
        "total_reviews",
        "captured_at",
    ]
    list_filter = ["platform"]
    readonly_fields = [
        "platform",
        "product_count",
        "avg_price",
        "min_price",
        "max_price",
        "avg_rating",
        "total_reviews",
        "scrape_result",
        "captured_at",
    ]
