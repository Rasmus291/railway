from rest_framework import serializers

from marketradar.app.models import Competitor


class CompetitorSerializer(serializers.ModelSerializer):
    product_count = serializers.IntegerField(read_only=True, default=0)

    class Meta:
        model = Competitor
        fields = [
            "id",
            "name",
            "website_url",
            "scraper_key",
            "description",
            "is_active",
            "product_count",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "created_at", "updated_at"]
