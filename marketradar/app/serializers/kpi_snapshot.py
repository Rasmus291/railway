from rest_framework import serializers

from marketradar.app.models import KPISnapshot


class KPISnapshotSerializer(serializers.ModelSerializer):
    competitor_name = serializers.CharField(
        source="competitor.name", read_only=True
    )

    class Meta:
        model = KPISnapshot
        fields = [
            "id",
            "competitor",
            "competitor_name",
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
