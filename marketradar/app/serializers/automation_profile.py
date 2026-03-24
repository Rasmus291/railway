from __future__ import annotations

from datetime import timedelta

from django.utils import timezone
from rest_framework import serializers

from marketradar.app.models import AutomationProfile, Platform, ScrapeResult
from marketradar.app.serializers.platform import PlatformSerializer


class AutomationProfileSerializer(serializers.ModelSerializer):
    platforms = PlatformSerializer(many=True, read_only=True)
    platform_ids = serializers.PrimaryKeyRelatedField(
        many=True,
        queryset=Platform.objects.filter(is_active=True),
        source="platforms",
        write_only=True,
    )
    keywords = serializers.SerializerMethodField()
    keyword_count = serializers.SerializerMethodField()
    last_activity_at = serializers.SerializerMethodField()
    next_run_at = serializers.SerializerMethodField()

    class Meta:
        model = AutomationProfile
        fields = [
            "id",
            "name",
            "platforms",
            "platform_ids",
            "keywords_text",
            "keywords",
            "keyword_count",
            "frequency_hours",
            "is_active",
            "last_run_at",
            "last_activity_at",
            "next_run_at",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "last_run_at", "last_activity_at", "next_run_at", "created_at", "updated_at"]

    def validate_frequency_hours(self, value):
        if value < 1:
            raise serializers.ValidationError("frequency_hours must be at least 1.")
        return value

    def validate(self, attrs):
        platforms = attrs.get("platforms")
        if platforms is not None and not platforms:
            raise serializers.ValidationError({"platform_ids": "Select at least one platform."})
        return attrs

    def get_keywords(self, obj):
        return obj.keywords_list

    def get_keyword_count(self, obj):
        return len(obj.keywords_list)

    def _get_last_activity_cached(self, obj):
        cache = getattr(self, "_last_activity_cache", None)
        if cache is None:
            cache = {}
            self._last_activity_cache = cache
        if obj.pk in cache:
            return cache[obj.pk]

        platform_ids = list(obj.platforms.values_list("id", flat=True))
        if not platform_ids:
            cache[obj.pk] = None
            return None

        keywords = {k.strip().lower() for k in obj.keywords_list if k.strip()}
        qs = (
            ScrapeResult.objects
            .filter(platform_id__in=platform_ids, status=ScrapeResult.Status.SUCCESS)
            .order_by("-scraped_at")
            .values("query", "scraped_at")[:400]
        )

        match = None
        for row in qs:
            query = (row.get("query") or "").strip().lower()
            if not keywords or query in keywords:
                match = row.get("scraped_at")
                break

        cache[obj.pk] = match
        return match

    def get_last_activity_at(self, obj):
        return self._get_last_activity_cached(obj)

    def get_next_run_at(self, obj):
        base = obj.last_run_at or self._get_last_activity_cached(obj) or obj.created_at or timezone.now()
        return base + timedelta(hours=max(1, obj.frequency_hours or 24))
