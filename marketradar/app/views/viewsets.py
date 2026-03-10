from django.db.models import Count
from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from marketradar.app.models import Competitor, Product, ScrapeResult
from marketradar.app.serializers import (
    CompetitorSerializer,
    ProductSerializer,
    ScrapeResultSerializer,
)


class CompetitorViewSet(viewsets.ModelViewSet):
    """CRUD for competitors."""

    queryset = Competitor.objects.annotate(product_count=Count("products"))
    serializer_class = CompetitorSerializer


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
