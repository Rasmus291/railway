import django, os
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'marketradar.settings')
django.setup()
from marketradar.app.models import ScrapeResult
for r in ScrapeResult.objects.order_by('-scraped_at')[:5]:
    err = (r.error_message or '')[:100]
    print(f"ID={r.id} | platform={r.platform} | status={r.status} | products={r.products_found} | duration={r.duration_seconds}s | error={err} | scraped={r.scraped_at}")
