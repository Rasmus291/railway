"""Management Command: Scrapt Test-Produkte und zeigt Relevanz-Scores.

Scrapt jedes Produkt aus der Test-Klasse über Google Shopping und zeigt
welchen Score die echten Suchergebnisse zurückbekommen.

Verwendung:
    python manage.py scrape_relevance_test
    python manage.py scrape_relevance_test --min-score 3
    python manage.py scrape_relevance_test --category competitors
"""
from __future__ import annotations

import textwrap
from typing import Any

from django.core.management.base import BaseCommand
from django.conf import settings

from marketradar.app.relevance import score_product


# ── Test-Produkte (direkt aus test_relevance.py) ─────────────────────
TEST_PRODUCTS: list[dict] = [
    # Direkte Konkurrenten
    # db_search_keyword: used to find a matching product in the DB for thumbnail/link
    {"name": "Zirkulin Vital Mikronährstoffkonzentrat", "category": "competitors", "expect_min": 3, "db_search_keyword": "Zirkulin Vital Mikronährstoffkonzentrat"},
    {"name": "Orthomol Immun Sport", "category": "competitors", "expect_min": 3, "db_search_keyword": "Orthomol Immun"},
    {"name": "Juice Plus+ Obst & Gemüse Kapseln", "category": "competitors", "expect_min": 3, "db_search_keyword": "Juice Plus"},
    {"name": "FitLine Activize Oxyplus", "category": "competitors", "expect_min": 3, "db_search_keyword": "FitLine"},
    {"name": "Cellagon T.GO", "category": "competitors", "expect_min": 3, "db_search_keyword": "Cellagon"},
    {"name": "Regulatpro Metabolic flüssig", "category": "competitors", "expect_min": 3, "db_search_keyword": "Regulatpro"},
    {"name": "Dr. Wolz Vitalkomplex", "category": "competitors", "expect_min": 3, "db_search_keyword": "Dr. Wolz Vitalkomplex"},
    {"name": "Dr. Wolz Zell Oxygen", "category": "competitors", "expect_min": 3, "db_search_keyword": "Dr. Wolz"},
    {"name": "Lebenskraftpur Basenbad Konzentrat", "category": "competitors", "expect_min": 3, "db_search_keyword": "Lebenskraftpur"},
    {"name": "Sunday Natural Multivitamin", "category": "competitors", "expect_min": 3, "db_search_keyword": "sunday"},
    {"name": "Feel Natural Vitalstoffkonzentrat", "category": "competitors", "expect_min": 3, "db_search_keyword": "Regulatpro"},
    # Supplements (Grauzone Nicht-flüssig)
    {"name": "Doppelherz Multi Immun Liquid", "category": "supplements", "expect_min": 1, "db_search_keyword": "Doppelherz"},
    {"name": "Nature Love Multivitamin Komplex", "category": "supplements", "expect_min": 1, "db_search_keyword": "Nature Love"},
    {"name": "GloryFeel Multivitamin Hochdosiert", "category": "supplements", "expect_min": 1, "db_search_keyword": "GloryFeel"},
    {"name": "Taxofit Vitamin C 1000 Depot Tabletten", "category": "supplements", "expect_min": 1, "db_search_keyword": "Taxofit Vitamin"},
    {"name": "Salus Eisen Vital Tonikum", "category": "supplements", "expect_min": 1, "db_search_keyword": "Floradix Eisen"},
    {"name": "Salus Multi-Vitamin-Energetikum Tonikum 250 ml", "category": "grayzone", "expect_min": 3,
     "db_search_keyword": "Salus Multi-Vitamin",
     "desc": "250 ml Lösung. Natürliches Multivitamin-Tonikum mit B-Vitaminen, Vitamin C, Magnesium. Für Energie und Wohlbefinden. Flüssig, vegan."},
    {"name": "Rabenhorst Brennessel Eisen Saft", "category": "supplements", "expect_min": 1, "db_search_keyword": "rabenhorst"},
    {"name": "Centrum Multivitamin Tabletten", "category": "supplements", "expect_min": 1, "db_search_keyword": "Centrum Für Sie"},
    {"name": "Naturtreu Bio Vitamin B Komplex", "category": "supplements", "expect_min": 1, "db_search_keyword": "NATURTREU"},
    # Grauzonen (sollten Normal oder höher sein)
    {"name": "Vitalkomplex Dr. Wolz 500 ml", "category": "grayzone", "expect_min": 3, "db_search_keyword": "Vital-Komplex Dr. Wolz"},
    {"name": "Basis Aktiv Konzentrat Mikronährstoff", "category": "grayzone", "expect_min": 2, "db_search_keyword": "Zirkulin Vital"},
    {"name": "Kneipp Vital Energie Saft", "category": "grayzone", "expect_min": 1, "db_search_keyword": "Kneipp Ashwagandha"},
    # Irrelevant
    {"name": "Capri-Sun Orange Saftgetränk", "category": "irrelevant", "expect_max": 0, "db_search_keyword": "Capri"},
    {"name": "WC-Reiniger Bad Dusche Reinigung", "category": "irrelevant", "expect_max": 0},
    {"name": "Bürostuhl ergonomisch höhenverstellbar", "category": "irrelevant", "expect_max": 0},
    {"name": "IKEA KALLAX Regal weiß", "category": "irrelevant", "expect_max": 0},
    {"name": "Granini Orangensaft 1 Liter", "category": "irrelevant", "expect_max": 0, "db_search_keyword": "Granini"},
    {"name": "Haustier Hund Futter Trockenfutter", "category": "irrelevant", "expect_max": 0},
]


def _score_label(s: int) -> str:
    if s >= 4:
        return "✅ Sehr streng"
    if s >= 3:
        return "✅ Streng"
    if s >= 1:
        return "🟡 Normal"
    if s >= 0:
        return "⚪ Locker"
    return "❌ Irrelevant"


class Command(BaseCommand):
    help = "Scrapt Test-Produkte via Google Shopping und zeigt Relevanz-Scores"

    def add_arguments(self, parser):
        parser.add_argument(
            "--min-score", type=int, default=None,
            help="Nur Ergebnisse mit Score >= min-score anzeigen",
        )
        parser.add_argument(
            "--category", type=str, default=None,
            choices=["competitors", "supplements", "irrelevant"],
            help="Nur Produkte aus dieser Kategorie testen",
        )
        parser.add_argument(
            "--dry-run", action="store_true",
            help="Nicht wirklich scrapen, nur Score aus Produktname berechnen",
        )

    def handle(self, *args: Any, **options: Any):
        from marketradar.app.scrapers.google_shopping import GoogleShoppingScraper

        cat_filter = options.get("category")
        min_score = options.get("min_score")
        dry_run = options.get("dry_run", False)

        products = TEST_PRODUCTS
        if cat_filter:
            products = [p for p in products if p["category"] == cat_filter]

        if not getattr(settings, "SERPAPI_KEY", ""):
            self.stderr.write(self.style.ERROR("SERPAPI_KEY ist nicht gesetzt. Nur --dry-run möglich."))
            dry_run = True

        self.stdout.write(self.style.MIGRATE_HEADING(
            f"\n{'='*70}\n  Relevanz-Test: {len(products)} Produkte"
            + (" [DRY RUN]" if dry_run else " [Live-Scrape]")
            + f"\n{'='*70}"
        ))

        scraper = None if dry_run else GoogleShoppingScraper()

        passed = 0
        failed = 0

        for entry in products:
            name = entry["name"]
            expect_min = entry.get("expect_min")
            expect_max = entry.get("expect_max")

            if dry_run:
                # Berechne Score nur aus Namen (kein echtes Scraping)
                score = score_product(name, "")
                scored_products = [{"name": name, "score": score, "category": ""}]
            else:
                # Echter Google-Shopping-Scrape
                try:
                    results = scraper.scrape(query=name)
                except Exception as e:
                    self.stderr.write(f"  FEHLER bei '{name}': {e}")
                    continue

                scored_products = []
                for p in results[:5]:  # Top 5 Ergebnisse
                    desc = (p.extra_data or {}).get("description", "")
                    s = score_product(p.name, p.category, desc)
                    scored_products.append({"name": p.name, "score": s, "category": p.category})

            # ── Ausgabe ──────────────────────────────────────────────
            self.stdout.write(f"\n🔍 Suche: \"{name}\"")

            ok = True
            for result in scored_products:
                s = result["score"]
                row_label = _score_label(s)

                # Prüfe Erwartungen
                if expect_min is not None and s < expect_min:
                    ok = False
                    row_label += f"  ⚠️  Erwartet ≥{expect_min}"
                if expect_max is not None and s >= expect_max + 1:
                    ok = False
                    row_label += f"  ⚠️  Erwartet <{expect_max + 1}"

                trimmed_name = textwrap.shorten(result["name"], width=55, placeholder="…")
                self.stdout.write(f"   {s:+3d}  {row_label:<25}  {trimmed_name}")

            if ok:
                passed += 1
            else:
                failed += 1

        # ── Zusammenfassung ──────────────────────────────────────────
        self.stdout.write(f"\n{'─'*70}")
        self.stdout.write(f"  ✅ Bestanden: {passed}  ❌ Fehlgeschlagen: {failed}")
        if failed == 0:
            self.stdout.write(self.style.SUCCESS("  Alle Tests im grünen Bereich!"))
        else:
            self.stdout.write(self.style.WARNING(
                f"  {failed} Produkte außerhalb des erwarteten Score-Bereichs."
            ))
