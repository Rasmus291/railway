from rest_framework import serializers

from marketradar.app.models import Product


class ProductSerializer(serializers.ModelSerializer):
    platform_name = serializers.CharField(source="platform.name", read_only=True)
    brand_name = serializers.CharField(source="brand.name", read_only=True, default="")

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
            "extra_data",
            "first_seen_at",
            "last_seen_at",
        ]
        read_only_fields = ["id", "first_seen_at", "last_seen_at"]
