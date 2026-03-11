from django.utils import timezone
from rest_framework import serializers

from marketradar.app.models import Product


class ProductSerializer(serializers.ModelSerializer):
    platform_name = serializers.CharField(source="platform.name", read_only=True)
    brand_name = serializers.CharField(source="brand.name", read_only=True, default="")
    is_new = serializers.SerializerMethodField()
    price_change = serializers.SerializerMethodField()
    rank_change = serializers.SerializerMethodField()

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
            "canonical_id",
            "extra_data",
            "first_seen_at",
            "last_seen_at",
            "is_new",
            "price_change",
            "rank_change",
        ]
        read_only_fields = ["id", "first_seen_at", "last_seen_at"]

    def get_is_new(self, obj):
        """Product is 'new' if first seen within the last 7 days."""
        cutoff = timezone.now() - timezone.timedelta(days=7)
        return obj.first_seen_at >= cutoff if obj.first_seen_at else False

    def get_price_change(self, obj):
        """Return latest price delta from the most recent snapshot, or None."""
        snap = (
            obj.snapshots.filter(price_changed=True)
            .order_by("-captured_at")
            .values("price_delta", "price_previous")
            .first()
        )
        return snap

    def get_rank_change(self, obj):
        """Return latest rank delta from the most recent snapshot, or None."""
        snap = (
            obj.snapshots.filter(rank_changed=True)
            .order_by("-captured_at")
            .values("rank_delta", "rank_previous")
            .first()
        )
        return snap
