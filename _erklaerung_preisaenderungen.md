# Wie Preisänderungen auf dem Dashboard zustande kommen

## Datenfluss in 5 Schritten

### 1. Scrape erfasst Produkte
Bei jedem Scrape werden Produkte von Amazon/DocMorris/etc. geholt. 
Der aktuelle Preis wird im Product-Model gespeichert.

### 2. Snapshot wird erstellt
Für jedes gescrapedte Produkt wird ein ProductSnapshot erstellt.
- Datei: marketradar/app/models/product_snapshot.py, Zeile 84
- Methode: ProductSnapshot.create_from_scrape()
- Der Snapshot ist eine historische Aufnahme mit Preis, Rang, Bewertung usw.
- Pro Produkt gibt es also VIELE Snapshots über die Zeit

### 3. Dashboard wird geladen
Wenn du das Dashboard öffnest (http://127.0.0.1:8000/), 
macht das JavaScript einen API-Aufruf:

    GET /api/dashboard/price-movers/?days=7&limit=5&relevance_min=1&min_pct=15

- Datei: marketradar/app/templates/app/dashboard.html, Zeile 194

### 4. Die API berechnet die Preisänderungen LIVE
Funktion: dashboard_price_movers()
- Datei: marketradar/app/views/api.py, Zeile 1668

Was passiert:
1. Alle Snapshots der letzten 7 Tage werden geholt (nur echte Scrapes)
2. Pro Produkt: neuester Snapshot-Preis wird mit dem vorherigen verglichen
3. Berechnung: delta = neuer_preis - alter_preis
4. Berechnung: prozent = |delta / alter_preis * 100|
5. Nur Änderungen >= 15% werden angezeigt
6. Nur Produkte mit Relevanz-Score >= 1
7. Max. 5 Produkte pro Richtung (teurer / günstiger)

### 5. Anzeige im Dashboard-Widget "Preis-Änderungen"
- Datei: marketradar/app/templates/app/dashboard.html, Zeilen 198-223

Das Widget zeigt:
- ROT "Teurer geworden": z.B. 24,99 EUR -> 29,99 EUR (+20%)
- GRUEN "Günstiger geworden": z.B. 19,99 EUR -> 14,99 EUR (-25%)

## Zusammenfassung
Die Preisänderungen auf dem Dashboard entstehen, indem die API 
die letzten zwei Scrape-Snapshots jedes Produkts vergleicht, 
die Differenz in Prozent berechnet, und nur Änderungen >= 15% 
bei relevanten Produkten anzeigt.

## Relevante Dateien
- Model: marketradar/app/models/product_snapshot.py (Zeilen 39-46, 84-117)
- API: marketradar/app/views/api.py (Zeilen 1668-1770)
- Template: marketradar/app/templates/app/dashboard.html (Zeilen 49-62, 194-225)
- Serializer: marketradar/app/serializers/product.py (Zeilen 86-100)
