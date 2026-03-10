from django.db.models import Avg, Count, Min, Max
from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from marketradar.app.models import Competitor, Product, ScrapeResult, KPISnapshot
from marketradar.app.serializers import (
    CompetitorSerializer,
    ProductSerializer,
    ScrapeResultSerializer,
    KPISnapshotSerializer,
)


class CompetitorViewSet(viewsets.ModelViewSet):
    """CRUD for competitors."""

    queryset = Competitor.objects.annotate(product_count=Count("products"))
    serializer_class = CompetitorSerializer

    @action(detail=True, methods=["get"])
    def profile(self, request, pk=None):
        """Aggregated competitor profile with pricing, rating, and category stats."""
        competitor = self.get_object()
        products = Product.objects.filter(competitor=competitor)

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
            ScrapeResult.objects.filter(competitor=competitor)
            .order_by("-scraped_at")
            .values("status", "scraped_at", "products_found")
            .first()
        )

        return Response({
            "competitor": {
                "id": competitor.id,
                "name": competitor.name,
                "website_url": competitor.website_url,
                "is_active": competitor.is_active,
            },
            "product_count": products.count(),
            "pricing": price_stats,
            "rating": rating_stats,
            "categories": categories,
            "last_scrape": last_scrape,
        })


class ProductViewSet(viewsets.ReadOnlyModelViewSet):
    """Read-only access to products, with stats and categories actions."""

    queryset = Product.objects.select_related("competitor")
    serializer_class = ProductSerializer
    filterset_fields = ["competitor", "category", "currency"]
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


class ScrapeResultViewSet(viewsets.ReadOnlyModelViewSet):
    """Read-only access to scrape results."""

    queryset = ScrapeResult.objects.select_related("competitor")
    serializer_class = ScrapeResultSerializer
    filterset_fields = ["competitor", "status"]
    ordering_fields = ["scraped_at", "duration_seconds"]


class KPISnapshotViewSet(viewsets.ReadOnlyModelViewSet):
    """Read-only access to historical KPI snapshots."""

    queryset = KPISnapshot.objects.select_related("competitor")
    serializer_class = KPISnapshotSerializer
    filterset_fields = ["competitor"]
    ordering_fields = ["captured_at"]

    @action(detail=False, methods=["get"])
    def latest(self, request):
        """Return the most recent snapshot per competitor."""
        from django.db.models import Max, Subquery, OuterRef

        latest_ids = (
            KPISnapshot.objects.values("competitor")
            .annotate(latest_id=Max("id"))
            .values_list("latest_id", flat=True)
        )
        snapshots = KPISnapshot.objects.filter(id__in=latest_ids).select_related(
            "competitor"
        )
        serializer = self.get_serializer(snapshots, many=True)
        return Response(serializer.data)
