# Fix: DocMorris (und andere JS-heavy Sites) – Firecrawl Timeout

**Datum:** 2026-03-17 10:00  
**Status:** abgeschlossen

## Problem
Bei der Suche auf DocMorris über den `firecrawl_search`-Scraper wurden keine Produkte gefunden. Der Scraper probiert 8 Such-URL-Patterns durch, und das korrekte Pattern (`/search?query=`) wurde zwar erkannt, schlug aber mit einem **Firecrawl Request Timeout** fehl.

## Ursache
1. DocMorris hat schweres JavaScript (Cookie-Consent-Wall, SPA-Rendering)
2. Der Firecrawl-Default-Timeout war zu kurz um die Seite vollständig zu rendern
3. Nur das `extract`-Format wurde verwendet – die Kombination `markdown+extract` ist nachweislich schneller (16s statt 37s)

## Lösung
In allen Firecrawl-basierten Scrapern wurden zwei Änderungen gemacht:
1. **`timeout: 60000`** (60 Sekunden) als expliziter Parameter
2. **`formats: ["markdown", "extract"]`** statt nur `["extract"]` – Markdown-Vorverarbeitung beschleunigt die Extraktion

### Geänderte Dateien
- `marketradar/app/scrapers/firecrawl_search.py` – Pattern-Discovery und Pagination
- `marketradar/app/scrapers/otto.py` – Pagination-Loop
- `marketradar/app/scrapers/shop_apotheke.py` – Pagination-Loop  
- `marketradar/app/scrapers/rewe.py` – Pagination-Loop

## Test
```
Query: "vitamin" auf DocMorris
Vorher: 0 Produkte (Timeout nach ~100s)
Nachher: 10 Produkte (nach Normalisierung, in ~60s)
```
