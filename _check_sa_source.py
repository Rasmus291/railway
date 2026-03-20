"""Check what source Shop Apotheke products came from."""
import os, django
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'marketradar.settings')
django.setup()
from marketradar.app.models.products import Product

sa = Product.objects.filter(platform__name__icontains='shop apotheke')
for p in sa[:15]:
    source = (p.extra_data or {}).get('source', '?')
    print(f"{p.name[:40]:40s} | source={source:10s} | price={p.price} | rating={p.rating} | reviews={p.review_count}")
