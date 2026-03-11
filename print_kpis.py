import os
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'marketradar.settings')

import django
django.setup()

from marketradar.app.models import Competitor, KPISnapshot, Product


def print_all_kpis():
    """Print KPI snapshots per competitor."""
    for competitor in Competitor.objects.all():
        print(f"\n{'='*80}")
        print(f"Competitor: {competitor.name}  (scraper: {competitor.scraper_key})")
        print(f"{'='*80}")

        # KPI Snapshots
        snapshots = competitor.kpi_snapshots.order_by('-captured_at')
        if snapshots.exists():
            print(f"\n  KPI Snapshots:")
            print(f"  {'Datum':<20} {'Produkte':>8} {'Avg Preis':>10} {'Min Preis':>10} {'Max Preis':>10} {'Avg Rating':>10} {'Reviews':>8}")
            print(f"  {'-'*20} {'-'*8} {'-'*10} {'-'*10} {'-'*10} {'-'*10} {'-'*8}")
            for snap in snapshots:
                print(f"  {snap.captured_at:%Y-%m-%d %H:%M:<20} {snap.product_count:>8} {snap.avg_price or 0:>10.2f} {snap.min_price or 0:>10.2f} {snap.max_price or 0:>10.2f} {snap.avg_rating or 0:>10.2f} {snap.total_reviews:>8}")
        else:
            print("  Keine KPI Snapshots vorhanden.")

        # Product Table
        products = Product.objects.filter(competitor=competitor).order_by('rank', 'name')
        if products.exists():
            print(f"\n  Produkte ({products.count()}):")
            print(f"  {'#':>4} {'Name':<40} {'Preis':>8} {'Rating':>7} {'Reviews':>8} {'Rank':>5} {'Rank-Kategorie':<25}")
            print(f"  {'-'*4} {'-'*40} {'-'*8} {'-'*7} {'-'*8} {'-'*5} {'-'*25}")
            for p in products:
                name = (p.name[:37] + '...') if len(p.name) > 40 else p.name
                print(f"  {p.rank or '-':>4} {name:<40} {p.price or 0:>8.2f} {p.rating or 0:>7.1f} {p.review_count or 0:>8} {p.rank or '-':>5} {p.rank_category:<25}")
        else:
            print("  Keine Produkte vorhanden.")

    print()


if __name__ == "__main__":
    print_all_kpis()
