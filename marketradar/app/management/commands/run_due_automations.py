from __future__ import annotations

from datetime import timedelta
from typing import Any

from django.core.management.base import BaseCommand
from django.utils import timezone

from marketradar.app.models import AutomationProfile
from marketradar.app.shared.automation_runner import run_automation_profile


class Command(BaseCommand):
    help = "Run all active automation profiles that are due by frequency_hours."

    def add_arguments(self, parser):
        parser.add_argument(
            "--profile-id",
            type=int,
            default=0,
            help="Optional: run only one profile ID (ignores due-time check).",
        )

    def handle(self, *args: Any, **options: Any):
        now = timezone.now()
        profile_id = int(options.get("profile_id") or 0)

        qs = AutomationProfile.objects.filter(is_active=True).prefetch_related("platforms")
        if profile_id:
            qs = qs.filter(id=profile_id)

        profiles = list(qs)
        if not profiles:
            self.stdout.write("No active automation profiles found.")
            return

        due_profiles: list[AutomationProfile] = []
        for profile in profiles:
            if profile_id:
                due_profiles.append(profile)
                continue
            base = profile.last_run_at or profile.created_at or now
            next_run_at = base + timedelta(hours=max(1, profile.frequency_hours or 24))
            if next_run_at <= now:
                due_profiles.append(profile)

        if not due_profiles:
            self.stdout.write("No automation profiles are due right now.")
            return

        total_runs = 0
        total_errors = 0

        for profile in due_profiles:
            self.stdout.write(f"Running profile #{profile.id}: {profile.name}")
            result = run_automation_profile(profile)
            if result.get("error"):
                self.stdout.write(self.style.WARNING(f"  Skipped: {result['error']}"))
                total_errors += 1
                continue

            run_count = len(result.get("runs") or [])
            error_count = len(result.get("errors") or [])
            total_runs += run_count
            total_errors += error_count

            self.stdout.write(f"  Runs: {run_count}")
            self.stdout.write(f"  Errors: {error_count}")

        self.stdout.write(self.style.SUCCESS("Due automation processing finished."))
        self.stdout.write(f"Profiles processed: {len(due_profiles)}")
        self.stdout.write(f"Scrape runs executed: {total_runs}")
        self.stdout.write(f"Errors: {total_errors}")
