import django, os
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'marketradar.settings')
django.setup()
from marketradar.app.models import Product
from collections import Counter

products = Product.objects.all().select_related('platform')
print(f'Gesamtzahl Produkte: {products.count()}')
print()

# Check canonical_id coverage
with_canonical = products.exclude(canonical_id__isnull=True).exclude(canonical_id='')
without_canonical = products.filter(canonical_id__isnull=True) | products.filter(canonical_id='')
print(f'Mit canonical_id: {with_canonical.count()}')
print(f'Ohne canonical_id: {without_canonical.count()}')
print()

# Group by canonical_id to find groups with multiple products
canonical_groups = {}
for p in products:
    cid = p.canonical_id or ''
    if cid:
        if cid not in canonical_groups:
            canonical_groups[cid] = []
        canonical_groups[cid].append(p)

multi_groups = {k: v for k, v in canonical_groups.items() if len(v) > 1}
single_groups = {k: v for k, v in canonical_groups.items() if len(v) == 1}

print(f'Canonical-Gruppen mit 1 Produkt: {len(single_groups)}')
print(f'Canonical-Gruppen mit 2+ Produkten: {len(multi_groups)}')
print()

for cid, prods in sorted(multi_groups.items()):
    print(f'=== {cid} ({len(prods)} Produkte) ===')
    for p in prods:
        plat = p.platform.name if p.platform else '?'
        print(f'  ID={p.id} | {plat} | {p.name[:60]} | ExtID={p.external_id}')
    print()

# Show products without canonical_id
print('=== Produkte OHNE canonical_id ===')
for p in without_canonical:
    plat = p.platform.name if p.platform else '?'
    print(f'  ID={p.id} | {plat} | {p.name[:60]} | ExtID={p.external_id}')
