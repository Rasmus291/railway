from rest_framework import serializers

from marketradar.app.models import KPISnapshot


class KPISnapshotSerializer(serializers.ModelSerializer):
    platform_name = serializers.CharField(
        source="platform.name", read_only=True
    )

    class Meta:
        model = KPISnapshot
        fields = [
            "id",
            "platform",
            "platform_name",
            "product_count",
            "avg_price",
            "min_price",
            "max_price",
            "avg_rating",
            "total_reviews",
            "scrape_result",
            "captured_at",
        ]
        read_only_fields = fields
