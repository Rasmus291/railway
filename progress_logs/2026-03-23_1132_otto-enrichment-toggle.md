# Run Log — 2026-03-23 11:32

## Goal
Für Otto Bild, Verkäufer und Rating sichtbar machen und das teurere Detail-Enrichment optional steuerbar machen.

## Files Touched
- marketradar/app/scrapers/otto.py
- marketradar/app/templates/app/scrape.html
- progress_logs/2026-03-23_1132_otto-enrichment-toggle.md

## Step-by-step Actions
1. Otto-Scraper, UI und gespeicherte Rohdaten geprüft.
2. Bestätigt: Suchseite liefert Basisdaten, aber Seller/Bild/Rating fehlen in der normalen Extraktion häufig.
3. Otto-Detailseiten analysiert:
   - Verkäufer vorhanden (`Verkäufer:`)
   - Kundenbewertung vorhanden (`Kundenbewertungen`, `X.Xvon 5`, `(N)`)
   - Bilder über `i.otto.de`-URLs vorhanden
4. `OttoScraper.scrape(...)` um optionales `enrich_details` erweitert.
5. Detail-Enrichment eingebaut für fehlende Felder:
   - `seller_name`
   - `rating`
   - `review_count`
   - `extra_data.thumbnail`
6. Schutz eingebaut: Wenn Otto nur einen Alternativartikel für einen nicht mehr lieferbaren Artikel zeigt, wird dieses Enrichment übersprungen, damit keine falschen Seller/Bilder übernommen werden.
7. Scrape-UI angepasst:
   - Otto-spezifischer Labeltext für Enrichment
   - Otto-Kostenabschätzung für Detail-Enrichment in Firecrawl-Credits
8. Temporäre Otto-Debug-Skripte wieder gelöscht.

## Commands Run + Outputs
1) `python manage.py check`
- Output: `System check identified no issues (0 silenced).`

2) Baseline ohne Otto-Enrichment:
- Query: `naturalplace protein`
- Output sample:
  - `no_enrich_found 98`
  - Produkte ohne Seller, ohne Rating, ohne Thumbnail

3) Detail-Probe auf Otto-Produktseite:
- Verkäufer im Markdown/HTML gefunden
- Ratings in `Kundenbewertungen` gefunden
- Bilder über `https://i.otto.de/i/otto/...` gefunden

4) Guard-Verifikation für Alternativartikel:
- Mehrere Otto-Treffer waren ausgelistet und führten auf Alternativseiten
- Diese werden jetzt erkannt und bewusst nicht für Fremddaten-Enrichment verwendet

## Verification
- Otto unterstützt jetzt optionales Detail-Enrichment über den bestehenden `enrich_details`-Schalter.
- UI macht sichtbar, dass Otto-Enrichment teuer sein kann.
- Projekt läuft weiter ohne Check-Fehler.
- Enrichment ist absichtlich defensiv: keine falschen Daten von Alternativartikeln.

## Status
DONE

## Next Step
Otto-Scrape in der UI mit aktiviertem Enrichment testen. Bei verfügbaren Artikeln sollten jetzt Bild/Verkäufer/Rating erscheinen; bei ausgelisteten Alternativseiten bleibt das Feld bewusst leer statt falsch.
