from rest_framework import serializers

from marketradar.app.models import Product


class ProductSerializer(serializers.ModelSerializer):
    competitor_name = serializers.CharField(source="competitor.name", read_only=True)

    class Meta:
        model = Product
        fields = [
            "id",
            "competitor",
            "competitor_name",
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
