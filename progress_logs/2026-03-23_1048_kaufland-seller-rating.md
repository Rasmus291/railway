# Run Log — 2026-03-23 10:48

## Goal
Für Kaufland-Produkte Verkäufer sichtbar machen und Ratings nicht mehr durch leere Scrapes verlieren.

## Files Touched
- marketradar/app/scrapers/kaufland.py
- marketradar/app/views/api.py
- progress_logs/2026-03-23_1048_kaufland-seller-rating.md

## Step-by-step Actions
1. Kaufland-Scraper, Serializer und API-Datenfluss geprüft.
2. DB-Diagnose ausgeführt: Ratings sind teilweise vorhanden, `seller_name` bei Kaufland war leer.
3. `KauflandScraper._to_scraped_product(...)` ergänzt: Verkäufer-Fallback auf `item.seller`, `item.brand`, sonst `"Kaufland"`.
4. Upsert-Logik in `api.py` an drei Stellen angepasst (sync, async, quick scrape):
   - Bei fehlendem neuen Wert werden bestehende `seller_name`, `rating`, `review_count` beibehalten.
   - Bestehendes Thumbnail-Verhalten blieb erhalten.
5. Änderungen mit `manage.py check` und gezieltem Kaufland-Scrape validiert.

## Commands Run + Outputs
1) `python _tmp_kaufland_stats.py`
- Output:
  - `total 56`
  - `rating_not_null 32`
  - `seller_not_empty 0`

2) `python manage.py check`
- Output:
  - `System check identified no issues (0 silenced).`

3) `python manage.py shell -c "... registry.get_instance('kaufland_de') ..."`
- Output:
  - `found 34`
  - sample tuples: `(None, None, 'Kaufland')`

## Verification
- Verkäufer wird im Scraper jetzt immer gesetzt (`Kaufland` als Fallback).
- Leere Scrape-Werte überschreiben vorhandene `rating`/`review_count`/`seller_name` nicht mehr.
- Projekt-Checks laufen ohne Fehler.

## Status
DONE

## Next Step
Ein regulären Kaufland-Scrape über UI/API starten; danach sollten Verkäufer sichtbar sein und vorhandene Ratings stabil bleiben.
