from rest_framework import serializers

from marketradar.app.models import Product, KeywordRankSnapshot
from marketradar.app.relevance import score_product, relevance_label, effective_score


class ProductSerializer(serializers.ModelSerializer):
    platform_name = serializers.CharField(source="platform.name", read_only=True)
    brand_name = serializers.CharField(source="brand.name", read_only=True, default="")
    is_new = serializers.SerializerMethodField()
    price_change = serializers.SerializerMethodField()
    rank_change = serializers.SerializerMethodField()
    last_scrape_result_id = serializers.SerializerMethodField()
    relevance = serializers.SerializerMethodField()
    relevance_score = serializers.SerializerMethodField()
    days_since_first_seen = serializers.SerializerMethodField()

    class Meta:
        model = Product
        fields = [
            "id",
            "platform",
            "platform_name",
            "brand",
            "brand_name",
            "seller_name",
            "external_id",
            "name",
            "url",
            "price",
            "currency",
            "rating",
            "review_count",
            "category",
            "rank",
            "rank_category",
            "exact_sales",
            "min_sales",
            "estimated_sales",
            "estimated_sales_30d",
            "estimated_sales_combined",
            "canonical_id",
            "extra_data",
            "manual_relevance",
            "first_seen_at",
            "last_seen_at",
            "is_new",
            "days_since_first_seen",
            "price_change",
            "rank_change",
            "last_scrape_result_id",
            "relevance",
            "relevance_score",
        ]
        read_only_fields = ["id", "first_seen_at", "last_seen_at"]

    def get_relevance(self, obj):
        """Return relevance label based on effective score (manual or auto)."""
        s = effective_score(obj)
        if s > 0:
            return "relevant"
        elif s < 0:
            return "irrelevant"
        return "neutral"

    def get_relevance_score(self, obj):
        """Return effective relevance score (manual override or auto)."""
        return effective_score(obj)

    def get_is_new(self, obj):
        """Product is 'new' if its most recent snapshot marked it as new."""
        latest = (
            obj.snapshots.order_by("-captured_at")
            .values("is_new")
            .first()
        )
        return latest["is_new"] if latest else False

    def get_days_since_first_seen(self, obj):
        """Integer: how many full days since first_seen_at (0 = today)."""
        from django.utils import timezone
        if not obj.first_seen_at:
            return None
        return (timezone.now() - obj.first_seen_at).days

    def get_price_change(self, obj):
        """Return latest price change info.

        If a price_changed snapshot exists, return delta + previous.
        Otherwise compare the last two distinct snapshot prices.
        """
        snap = (
            obj.snapshots.filter(price_changed=True)
            .order_by("-captured_at")
            .values("price_delta", "price_previous", "captured_at")
            .first()
        )
        if snap:
            return snap

        last_two = list(
            obj.snapshots.exclude(price__isnull=True)
            .order_by("-captured_at")
            .values("price", "captured_at")[:2]
        )
        if len(last_two) == 2 and last_two[0]["price"] != last_two[1]["price"]:
            delta = last_two[0]["price"] - last_two[1]["price"]
            return {
                "price_delta": delta,
                "price_previous": last_two[1]["price"],
                "captured_at": last_two[0]["captured_at"],
            }
        return None

    def get_rank_change(self, obj):
        """Return latest keyword-specific rank delta, or None.

        Requires a keyword context from the request (`rank_change_keyword`).
        Without a keyword, no rank delta is returned to avoid mixing ranks
        from different search queries.
        """
        request = self.context.get("request")
        keyword = ""
        if request is not None:
            keyword = (
                request.query_params.get("rank_change_keyword", "")
                or request.query_params.get("search_exact", "")
                or request.query_params.get("search", "")
            ).strip()
        if not keyword:
            return None

        last_two = list(
            KeywordRankSnapshot.objects
            .filter(product=obj, keyword=keyword)
            .order_by("-captured_at")
            .values("rank", "captured_at")[:2]
        )
        if len(last_two) < 2:
            return None

        rank_now = last_two[0]["rank"]
        rank_previous = last_two[1]["rank"]
        if rank_now == rank_previous:
            return None

        return {
            "rank_delta": rank_now - rank_previous,
            "rank_previous": rank_previous,
            "keyword": keyword,
            "captured_at": last_two[0]["captured_at"],
        }

    def get_last_scrape_result_id(self, obj):
        """Return scrape_result_id of the latest snapshot for this product."""
        latest = (
            obj.snapshots.order_by("-captured_at")
            .values("scrape_result_id")
            .first()
        )
        return latest["scrape_result_id"] if latest else None
