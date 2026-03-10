from django.apps import AppConfig


class MarketRadarAppConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'marketradar.app'
    label = 'app'

    def ready(self):
        import marketradar.app.signals  # noqa: F401 — register signal handlers
