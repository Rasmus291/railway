from rest_framework import serializers

from marketradar.app.models import ScrapeResult


class ScrapeResultSerializer(serializers.ModelSerializer):
    competitor_name = serializers.CharField(source="competitor.name", read_only=True)

    class Meta:
        model = ScrapeResult
        fields = [
            "id",
            "competitor",
            "competitor_name",
            "status",
            "products_found",
            "products_new",
            "products_updated",
            "duration_seconds",
            "error_message",
            "scraped_at",
        ]
        read_only_fields = ["id", "scraped_at"]
