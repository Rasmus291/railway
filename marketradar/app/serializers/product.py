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
            "estimated_sales_30d",
            "estimated_sales_combined",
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
        """Product is 'new' if its most recent snapshot marked it as new."""
        latest = (
            obj.snapshots.order_by("-captured_at")
            .values("is_new")
            .first()
        )
        return latest["is_new"] if latest else False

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
        """Return latest rank delta from the most recent snapshot, or None."""
        snap = (
            obj.snapshots.filter(rank_changed=True)
            .order_by("-captured_at")
            .values("rank_delta", "rank_previous")
            .first()
        )
        return snap
