from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("app", "0022_add_credit_breakdown"),
    ]

    operations = [
        migrations.CreateModel(
            name="AutomationProfile",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("name", models.CharField(max_length=200)),
                ("keywords_text", models.TextField(blank=True, default="")),
                ("frequency_hours", models.PositiveIntegerField(default=24, help_text="How often this automated scrape should run, in hours.")),
                ("is_active", models.BooleanField(default=True)),
                ("last_run_at", models.DateTimeField(blank=True, null=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
            ],
            options={"ordering": ["name", "id"]},
        ),
        migrations.AddField(
            model_name="automationprofile",
            name="platforms",
            field=models.ManyToManyField(blank=True, related_name="automation_profiles", to="app.platform"),
        ),
    ]
