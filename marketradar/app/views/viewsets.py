from datetime import timedelta

from django.db.models import Avg, Count, Min, Max, Q
from django.db.models.expressions import RawSQL
from django.utils import timezone
from rest_framework import serializers as drf_serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from marketradar.app.models import AutomationProfile, Platform, Product, ProductSnapshot, ScrapeResult, KPISnapshot
from marketradar.app.relevance import score_product, effective_score, MANUAL_RELEVANCE_SCORES
from marketradar.app.search_backends import generate_all_variants
from marketradar.app.shared.automation_runner import run_automation_profile
from marketradar.app.serializers import (
    AutomationProfileSerializer,
    PlatformSerializer,
    ProductSerializer,
    ProductSnapshotSerializer,
    ScrapeResultSerializer,
    KPISnapshotSerializer,
)


def _parse_keywords(raw: str) -> list[str]:
    raw = (raw or "").replace(",", "\n").replace(";", "\n")
    keywords: list[str] = []
    seen: set[str] = set()
    for line in raw.splitlines():
        keyword = line.strip()
        key = keyword.lower()
        if not keyword or key in seen:
            continue
        seen.add(key)
        keywords.append(keyword)
    return keywords


def _product_matches_keywords(product: Product, keywords: list[str]) -> bool:
    if not keywords:
        return True
    extra = product.extra_data or {}
    found_via = [str(v).lower() for v in (extra.get("found_via_queries") or [])]
    haystacks = [
        (product.name or "").lower(),
        (product.seller_name or "").lower(),
        (product.category or "").lower(),
        str(extra.get("description") or "").lower(),
    ]
    for keyword in keywords:
        needle = keyword.lower()
        if any(needle in value for value in haystacks):
            return True
        if any(needle in value for value in found_via):
            return True
    return False


class AutomationProfileViewSet(viewsets.ModelViewSet):
    queryset = AutomationProfile.objects.prefetch_related("platforms")
    serializer_class = AutomationProfileSerializer

    @action(detail=False, methods=["post"], url_path="preview")
    def preview(self, request):
        platform_ids = request.data.get("platform_ids") or []
        keywords = _parse_keywords(request.data.get("keywords_text", ""))
        limit = max(1, min(int(request.data.get("limit") or 30), 100))

        try:
            platform_ids = [int(pid) for pid in platform_ids if str(pid).strip()]
        except (TypeError, ValueError):
            return Response({"error": "Invalid platform_ids."}, status=status.HTTP_400_BAD_REQUEST)

        qs = Product.objects.select_related("platform").order_by("-last_seen_at")
        if platform_ids:
            qs = qs.filter(platform_id__in=platform_ids)

        matches = []
        for product in qs:
            if _product_matches_keywords(product, keywords):
                matches.append(product)
            if len(matches) >= limit:
                break

        serializer = ProductSerializer(matches, many=True, context={"request": request})
        return Response({
            "count": len(matches),
            "keywords": keywords,
            "products": serializer.data,
        })

    @action(detail=True, methods=["post"], url_path="run-now")
    def run_now(self, request, pk=None):
        profile = self.get_object()
        result = run_automation_profile(profile)
        if result.get("error"):
            return Response({"error": result["error"]}, status=status.HTTP_400_BAD_REQUEST)

        return Response({
            "profile_id": profile.id,
            "runs": result.get("runs") or [],
            "errors": result.get("errors") or [],
            "last_run_at": result.get("last_run_at"),
        })

    @action(detail=False, methods=["get"], url_path="suggested-keywords")
    def suggested_keywords(self, request):
        """Return frequently appearing keywords/queries from recent products."""
        products = Product.objects.exclude(extra_data__isnull=True).exclude(extra_data={}).order_by('-id')[:500]
        keyword_freq = {}
        for product in products:
            extra_data = product.extra_data or {}
            queries = extra_data.get('found_via_queries', [])
            if isinstance(queries, list):
                for query in queries:
                    query = query.strip() if isinstance(query, str) else ''
                    if query and len(query) > 2:
                        keyword_freq[query] = keyword_freq.get(query, 0) + 1
        
        sorted_keywords = sorted(keyword_freq.items(), key=lambda x: x[1], reverse=True)
        top_keywords = [kw for kw, _freq in sorted_keywords[:30]]
        
        if len(top_keywords) < 10:
            default_keywords = [
                "Vitaldrink", "Mineraldrink", "Energie-Getränk",
                "Fitness-Drink", "Protein-Shake", "Bio-Getränk",
                "Sportgetränk", "Ergänzungsgetränk", "Wellness-Drink"
            ]
            for kw in default_keywords:
                if kw not in top_keywords and len(top_keywords) < 15:
                    top_keywords.append(kw)
        
        return Response({"keywords": top_keywords[:30]})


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
    filterset_fields = ["platform", "category", "currency", "seller_name", "canonical_id"]
    search_fields = ["name", "external_id"]
    ordering_fields = ["price", "rating", "last_seen_at", "rank"]

    def get_queryset(self):
        qs = super().get_queryset()

        # Relevance filter: ?relevance_min=<score_threshold>
        # Filters products whose relevance score >= threshold.
        # Levels:  -3 (sehr locker) → 0 (normal) → 2 (sehr streng)
        rel_min = self.request.query_params.get("relevance_min", "").strip()
        if rel_min:
            try:
                threshold = int(rel_min)
                # Products with manual_relevance are checked via effective_score,
                # others via automatic keyword scoring.
                matching_ids = [
                    pid for pid, name, cat, manual, extra in
                    Product.objects.values_list("id", "name", "category", "manual_relevance", "extra_data")
                    if (
                        MANUAL_RELEVANCE_SCORES.get(manual, score_product(
                            name, cat, 
                            (extra or {}).get("description", "")
                        ))
                        >= threshold
                    )
                ]
                qs = qs.filter(id__in=matching_ids)
            except ValueError:
                pass  # ignore invalid values

        # New-since filter: ?new_since=N  → products first_seen_at >= now - N days
        new_since = self.request.query_params.get("new_since", "").strip()
        if new_since:
            try:
                days = int(new_since)
                cutoff = timezone.now() - timedelta(days=days)
                qs = qs.filter(first_seen_at__gte=cutoff)
            except ValueError:
                pass  # ignore invalid values

        return qs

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

    @action(detail=False, methods=["get"], url_path="search-variants")
    def search_variants(self, request):
        """Return per-variant result counts for a search term.

        Counts are based on products whose ``extra_data.found_via_queries``
        contains the variant (set during variant scraping).  Falls back to
        name-based matching for products scraped before this feature.

        GET /api/products/search-variants/?q=Nahrungsergänzungsmittel
        →  [{"variant": "Nahrungsergänzungsmittel", "count": 30},
            {"variant": "Nahrungsergaenzungsmittel", "count": 2}, …]
        """
        term = request.query_params.get("q", "").strip()
        if not term:
            return Response([])

        variants = generate_all_variants(term)
        qs_base = self.get_queryset()

        result = []
        for variant in variants:
            # Primary: count products tagged with this query variant
            from django.conf import settings as _settings
            _engine = _settings.DATABASES['default']['ENGINE']
            if 'postgresql' in _engine:
                _sql = (
                    "SELECT id FROM app_product WHERE "
                    "extra_data IS NOT NULL AND "
                    "EXISTS (SELECT 1 FROM jsonb_array_elements_text(extra_data->'found_via_queries') AS val WHERE val = %s)"
                )
            else:
                _sql = (
                    "SELECT id FROM app_product WHERE EXISTS "
                    "(SELECT 1 FROM json_each(extra_data, '$.found_via_queries') WHERE value = %s)"
                )
            count = qs_base.filter(
                pk__in=RawSQL(_sql, [variant])
            ).count()

            # Fallback: if no tagged products, use name-based matching
            if count == 0:
                search_fields = self.search_fields or ["name"]
                q = Q()
                for field in search_fields:
                    q |= Q(**{f"{field}__icontains": variant})
                count = qs_base.filter(q).count()

            result.append({"variant": variant, "count": count})

        # Sort: highest count first, then alphabetically
        result.sort(key=lambda x: (-x["count"], x["variant"]))
        return Response(result)

    @action(detail=True, methods=["patch"], url_path="set-relevance")
    def set_relevance(self, request, pk=None):
        """Manually override relevance category for a product.

        PATCH /api/products/<id>/set-relevance/
        Body: {"manual_relevance": "competitor"|"relevant"|"irrelevant"|null}
        """
        product = self.get_object()
        value = request.data.get("manual_relevance")
        valid_values = [c[0] for c in Product.MANUAL_RELEVANCE_CHOICES] + [None]
        if value not in valid_values:
            return Response(
                {"error": f"Invalid value. Choices: {valid_values}"},
                status=status.HTTP_400_BAD_REQUEST,
            )
        product.manual_relevance = value
        product.save(update_fields=["manual_relevance"])
        return Response({
            "id": product.id,
            "manual_relevance": product.manual_relevance,
            "relevance_score": effective_score(product),
        })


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
