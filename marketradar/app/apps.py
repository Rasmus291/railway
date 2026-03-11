from django.apps import AppConfig


class MarketRadarAppConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'marketradar.app'
    label = 'app'

    def ready(self):
        import marketradar.app.signals  # noqa: F401 — register signal handlers

        # Register LaVita keyword filter in the shared filter pipeline
        from marketradar.app.shared.filters import register_filter
        from marketradar.app.shared.lavita_filter import lavita_keyword_filter
        register_filter("lavita_keywords", lavita_keyword_filter)
