# Run Log — 2026-03-23 11:02

## Goal
Kaufland soll den echten Verkäufer anzeigen (nicht pauschal "Kaufland") und verfügbare Ratings/Review-Counts aus der Search-Response übernehmen.

## Files Touched
- marketradar/app/scrapers/kaufland.py
- progress_logs/2026-03-23_1102_kaufland-real-seller-rating.md

## Step-by-step Actions
1. Live-Repro geprüft: Verkäufer war durch Fallback immer `Kaufland`.
2. Kaufland-Search-HTML analysiert und echte Muster gefunden:
   - `Verkäufer: <Name>`
   - `Durchschnittsbewertung: X,X von 5`
   - `Anzahl Bewertungen: N`
3. `KauflandScraper.scrape(...)` überschrieben, um `markdown + html` zu laden.
4. URL-basierte Metrik-Map aus HTML implementiert (`seller`, `rating`, `review_count`) und in Items gemerged.
5. Harten Verkäufer-Fallback `"Kaufland"` entfernt (`seller_name` bleibt leer, wenn nicht extrahierbar).
6. Validiert: echte Verkäufernamen erscheinen, Ratings erscheinen wo vorhanden.

## Commands Run + Outputs
1) `python manage.py shell -c "... kaufland_de ... run('mikronährstoffkonzentrat') ..."`
- Vor Fix: Seller immer `Kaufland`.
- Nach Fix: Seller z. B. `apohealth`, `ICP`, `mituso`, `AltaShop`, `vivienneshop`.

2) `python manage.py check`
- Output: `System check identified no issues (0 silenced).`

3) `python manage.py shell -c "... print(name, seller, rating, review_count) ..."`
- Output (Sample):
  - `('Bestseller', 'WR-Products', 4.7, 235)`
  - `('Bestseller', 'MetaFlow', 4.4, 89)`
  - weitere Items mit echtem Seller, teils ohne Rating (quelle liefert nicht überall Werte).

## Verification
- Echter Verkäufer wird jetzt aus Kaufland-HTML extrahiert und gesetzt.
- Ratings/Review-Counts werden zusätzlich übernommen, wenn in der Search-HTML vorhanden.
- Kein Framework-Fehler durch Änderung.

## Status
DONE

## Next Step
Einen regulären Kaufland-Run über die UI starten und Tabelle neu laden; Verkäufer-Spalte sollte jetzt echte Seller zeigen statt `Kaufland`.
