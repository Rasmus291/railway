from __future__ import annotations

import json
from typing import Any

from django.core.management.base import BaseCommand, CommandError
from rest_framework.test import APIRequestFactory

from marketradar.app.models import Platform
from marketradar.app.views.api import trigger_scrape


class Command(BaseCommand):
    help = "Run a persisted scrape via the existing API pipeline for scheduler/cron usage."

    def add_arguments(self, parser):
        parser.add_argument("--platform-id", type=int, default=0, help="Platform ID to scrape")
        parser.add_argument("--query", type=str, required=True, help="Keyword/query to scrape")
        parser.add_argument("--page-limit", type=int, default=0, help="Optional max pages limit")
        parser.add_argument("--enrich-details", action="store_true", help="Enable detail enrichment if supported")
        parser.add_argument(
            "--no-expand-variants",
            action="store_true",
            help="Disable automatic umlaut/ASCII variant expansion",
        )

    def handle(self, *args: Any, **options: Any):
        platform_id = int(options.get("platform_id") or 0)
        query = (options.get("query") or "").strip()
        page_limit = int(options.get("page_limit") or 0)
        enrich_details = bool(options.get("enrich_details"))
        expand_variants = not bool(options.get("no_expand_variants"))

        if not platform_id:
            raise CommandError("--platform-id is required.")
        if not query:
            raise CommandError("--query is required.")

        try:
            platform = Platform.objects.get(pk=platform_id)
        except Platform.DoesNotExist as exc:
            raise CommandError(f"Platform {platform_id} not found.") from exc

        payload = {
            "platform_id": platform.id,
            "query": query,
            "expand_variants": expand_variants,
            "enrich_details": enrich_details,
        }
        if page_limit > 0:
            payload["page_limit"] = page_limit

        request = APIRequestFactory().post("/api/scrape/", payload, format="json")
        response = trigger_scrape(request)

        if response.status_code >= 400:
            raise CommandError(json.dumps(response.data, ensure_ascii=False))

        self.stdout.write(self.style.SUCCESS("Automated scrape finished."))
        self.stdout.write(f"Platform: {platform.name} ({platform.scraper_key})")
        self.stdout.write(f"Query: {query}")
        self.stdout.write(json.dumps(response.data, ensure_ascii=False, indent=2, default=str))
