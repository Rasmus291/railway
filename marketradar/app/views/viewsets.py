from django.db.models import Avg, Count, Min, Max
from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from marketradar.app.models import Platform, Product, ProductSnapshot, ScrapeResult, KPISnapshot
from marketradar.app.serializers import (
    PlatformSerializer,
    ProductSerializer,
    ProductSnapshotSerializer,
    ScrapeResultSerializer,
    KPISnapshotSerializer,
)


class PlatformViewSet(viewsets.ModelViewSet):
    """CRUD for platforms."""

    queryset = Platform.objects.annotate(product_count=Count("products"))
    serializer_class = PlatformSerializer

    @action(detail=True, methods=["get"])
    def profile(self, request, pk=None):
        """Aggregated platform profile with pricing, rating, and category stats."""
        platform = self.get_object()
        products = Product.objects.filter(platform=platform)

        price_stats = products.aggregate(
            avg_price=Avg("price"),
            min_price=Min("price"),
            max_price=Max("price"),
        )
        rating_stats = products.aggregate(
            avg_rating=Avg("rating"),
        )
        categories = list(
            products.values("category")
            .annotate(count=Count("id"))
            .order_by("-count")
        )
        last_scrape = (
            ScrapeResult.objects.filter(platform=platform)
            .order_by("-scraped_at")
            .values("status", "scraped_at", "products_found")
            .first()
        )

        return Response({
            "platform": {
                "id": platform.id,
                "name": platform.name,
                "website_url": platform.website_url,
                "is_active": platform.is_active,
            },
            "product_count": products.count(),
            "pricing": price_stats,
            "rating": rating_stats,
            "categories": categories,
            "last_scrape": last_scrape,
        })


class ProductViewSet(viewsets.ReadOnlyModelViewSet):
    """Read-only access to products, with stats, categories, and sellers actions."""

    queryset = Product.objects.select_related("platform")
    serializer_class = ProductSerializer
    filterset_fields = ["platform", "category", "currency", "seller_name"]
    search_fields = ["name", "external_id"]
    ordering_fields = ["price", "rating", "last_seen_at"]

    @action(detail=False, methods=["get"])
    def stats(self, request):
        from django.db.models import Avg, Min, Max

        qs = self.get_queryset()
        data = qs.aggregate(
            avg_price=Avg("price"),
            min_price=Min("price"),
            max_price=Max("price"),
            avg_rating=Avg("rating"),
            total=Count("id"),
        )
        return Response(data)

    @action(detail=False, methods=["get"])
    def categories(self, request):
        cats = (
            self.get_queryset()
            .values("category")
            .annotate(count=Count("id"))
            .order_by("-count")
        )
        return Response(list(cats))

    @action(detail=False, methods=["get"])
    def sellers(self, request):
        """Return distinct seller names with product count."""
        sellers = (
            self.get_queryset()
            .exclude(seller_name="")
            .values("seller_name")
            .annotate(count=Count("id"))
            .order_by("-count")
        )
        return Response(list(sellers))


class ScrapeResultViewSet(viewsets.ReadOnlyModelViewSet):
    """Read-only access to scrape results."""

    queryset = ScrapeResult.objects.select_related("platform")
    serializer_class = ScrapeResultSerializer
    filterset_fields = ["platform", "status"]
    ordering_fields = ["scraped_at", "duration_seconds"]


class ProductSnapshotViewSet(viewsets.ReadOnlyModelViewSet):
    """Read-only access to product snapshots (historical tracking)."""

    queryset = ProductSnapshot.objects.select_related("product", "product__platform")
    serializer_class = ProductSnapshotSerializer
    filterset_fields = ["product", "is_new", "price_changed", "rank_changed", "rating_changed"]
    ordering_fields = ["captured_at"]
    search_fields = ["product__name"]

    @action(detail=False, methods=["get"])
    def recent_changes(self, request):
        """Return snapshots with any change (price, rank, or rating) or new products."""
        from django.db.models import Q

        qs = self.get_queryset().filter(
            Q(is_new=True) | Q(price_changed=True) | Q(rank_changed=True) | Q(rating_changed=True)
        ).order_by("-captured_at")[:100]
        serializer = self.get_serializer(qs, many=True)
        return Response(serializer.data)


class KPISnapshotViewSet(viewsets.ReadOnlyModelViewSet):
    """Read-only access to historical KPI snapshots."""

    queryset = KPISnapshot.objects.select_related("platform")
    serializer_class = KPISnapshotSerializer
    filterset_fields = ["platform"]
    ordering_fields = ["captured_at"]

    @action(detail=False, methods=["get"])
    def latest(self, request):
        """Return the most recent snapshot per platform."""
        from django.db.models import Max, Subquery, OuterRef

        latest_ids = (
            KPISnapshot.objects.values("platform")
            .annotate(latest_id=Max("id"))
            .values_list("latest_id", flat=True)
        )
        snapshots = KPISnapshot.objects.filter(id__in=latest_ids).select_related(
            "platform"
        )
        serializer = self.get_serializer(snapshots, many=True)
        return Response(serializer.data)
