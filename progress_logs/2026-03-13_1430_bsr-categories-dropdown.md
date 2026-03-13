# 2026-03-13 1430 — BSR-Kategorien mit Dropdown-Auswahl

## Goal
BSR (Amazon Bestseller-Rang) soll pro Produkt alle Kategorien anzeigen — bei mehreren Kategorien mit Dropdown-Auswahl.

## Root Cause / Hintergrund
- BSR ist in SerpApi-Suchergebnissen (`engine=amazon`) **nicht enthalten** — nur die Suchposition
- BSR ist nur über die **Produktdetailseite** (`engine=amazon_product`) verfügbar
- Format: `product_details.best_sellers_rank[]` mit `extracted_rank` + `text` (Kategorie aus Text parsen)
- Ein Produkt kann in **mehreren BSR-Kategorien** gerankt sein

## Files Touched
- `marketradar/app/scrapers/amazon.py`
  - `_extract_bsr_list()`: neue Funktion, extrahiert alle BSR-Kategorien aus verschiedenen SerpApi-Formaten
  - `_extract_bsr_category()`: nutzt jetzt `_extract_bsr_list()`
  - `_fetch_product_detail()`: extrahiert BSR aus `product_details.best_sellers_rank`
  - `_enrich_seller_brand()`: enriched jetzt *alle* Produkte ohne BSR (nicht nur die ohne seller_name)
  - `scrape()`: speichert `bsr_categories` in `extra_data`
- `marketradar/app/templates/app/products.html`
  - Neue `buildBsrCell()` JS-Funktion: zeigt BSR mit Dropdown bei mehreren Kategorien
- `marketradar/app/templates/app/platforms.html`
  - Neue `buildBsrCellPlatform()` JS-Funktion: gleiche BSR-Anzeige auf Plattform-Seite

## Verification
```
python _test_enrich.py (scrape vitaminsaft + enrich_details=True)
→ Vital Ultra: #187 in Drogerie & Körperpflege, #2 in Multivitaminpräparate & Mineralien
→ Zirkulin Vital: #365 in Drogerie & Körperpflege, #7 in Multivitaminpräparate & Mineralien
→ 54 Produkte, davon ~50+ mit BSR-Daten
```

## Status: DONE

## Next Steps
- Um BSR-Daten zu erhalten: Scrape mit `enrich_details: true` starten (kostet 1 SerpApi-Credit pro Produkt)
- Frontend: Dropdown ist bereits interaktiv — zeigt Kategorie + Rang pro Auswahl
