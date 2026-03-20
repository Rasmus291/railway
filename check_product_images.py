#!/usr/bin/env python
import os
import django
import json

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'marketradar.settings')
django.setup()

from marketradar.app.models import Product, RawScrapeData

# Check first 5 products with extra_data
print("=== Checking Product extra_data ===")
products = Product.objects.filter(extra_data__isnull=False)[:5]
for p in products:
    print(f"Product: {p.name[:50]}")
    print(f"  extra_data keys: {list(p.extra_data.keys()) if p.extra_data else 'empty'}")
    if p.extra_data:
        for k, v in list(p.extra_data.items())[:3]:
            print(f"    {k}: {str(v)[:100]}")
    print()

# Check raw_scrape_data for image references
print("\n=== Checking RawScrapeData for images ===")
raw_data = RawScrapeData.objects.all()[:5]
for rd in raw_data:
    print(f"External ID: {rd.external_id}")
    if rd.raw_data:
        keys = list(rd.raw_data.keys())
        print(f"  Keys: {keys[:10]}")
        for key in ['image', 'img', 'photo', 'image_url', 'image_urls', 'images']:
            if key in rd.raw_data:
                print(f"    {key}: {str(rd.raw_data[key])[:100]}")
    print()

# Check if any products have images
print("\n=== Products with image URLs ===")
count = 0
for p in Product.objects.all()[:50]:
    if p.extra_data and 'image_url' in p.extra_data:
        print(f"{p.name}: {p.extra_data['image_url'][:80]}")
        count += 1
if count == 0:
    print("No products have 'image_url' in extra_data")
