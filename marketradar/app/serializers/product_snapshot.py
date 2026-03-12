from rest_framework import serializers

from marketradar.app.models import ProductSnapshot


class ProductSnapshotSerializer(serializers.ModelSerializer):
    product_name = serializers.CharField(source="product.name", read_only=True)
    platform_name = serializers.CharField(source="product.platform.name", read_only=True)

    class Meta:
        model = ProductSnapshot
        fields = [
            "id",
            "product",
            "product_name",
            "platform_name",
            "scrape_result",
            "price",
            "currency",
            "rating",
            "review_count",
            "rank",
            "rank_category",
            "seller_name",
            "is_new",
            "price_changed",
            "price_previous",
            "price_delta",
            "rank_changed",
            "rank_previous",
            "rank_delta",
            "rating_changed",
            "rating_previous",
            "review_count_changed",
            "review_count_previous",
            "review_count_delta",
            "captured_at",
        ]
        read_only_fields = ["id", "captured_at"]
