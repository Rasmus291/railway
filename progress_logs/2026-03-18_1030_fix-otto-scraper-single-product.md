# 2026-03-18 — Fix: Otto Scraper findet nur 1 Produkt

## Ziel
Ursache finden und beheben, warum der Otto-Scraper nur ein einziges Produkt findet, obwohl Otto.de hunderte Ergebnisse zeigt.

## Diagnose

### Schritt 1: Firecrawl-LLM-Extraktion direkt testen
- **Ergebnis:** LLM-Extraktion liefert 7-18 Produkte (nicht-deterministisch), aber nie alle ~120 pro Seite.
- **Erkenntnis:** LLM hat begrenzte Kontextlänge, kann nicht alle Produkte aus dem 46KB-Markdown extrahieren.

### Schritt 2: Datenbank prüfen
- Einziger Otto-Scrape: `products_found=1`, Keyword: `mikronaehrstoffkonzentrat` (ASCII-Variante).
- Gespeichertes Produkt hatte Platzhalter-URL: `https://www.otto.de/i/otto/lh_platzhalter_ohne_abbildung`
- LLM interpretierte Platzhalter-Element als Produkt bei leeren Suchergebnissen.

### Schritt 3: Seitenstruktur analysiert
Otto.de Search-Seite hat zwei Bereiche:
1. **JS-gerendert** (oben): 120 Produktkarten mit Name, Preis, Reviews, Bild — aber keine `/p/` URLs
2. **Statisches HTML** (unten): 100 Markdown-Links mit `/p/` URLs — aber keine Preise

### Schritt 4: Dual-Mode-Lösung entwickelt
- JS-Scrape (mit `actions: wait+scroll`) → 120 Produkte mit allen Details (Preis, Reviews, Bild)
- Static-Scrape → 100 Produkt-URLs
- Merge per Name-Matching (3 Stufen: exact → substring → word-set overlap)

## Fix (Datei: `marketradar/app/scrapers/otto.py`)

### Komplett-Umbau des Scrapers:
1. **LLM-Extract entfernt** → durch Markdown-Parsing ersetzt
2. **Dual-Mode-Scrape**: JS-rendered + Static pro Seite
3. **Bild-Block-Parser**: Extrahiert Name, Preis, Reviews, Bild-URL aus Markdown-Bildern
4. **Link-Parser**: Extrahiert Produkt-URLs aus Markdown-Links
5. **3-Stufen-Merge**: Kombiniert beide Datenquellen per Name-Matching
6. **URL-Validierung**: Nur `/p/`-URLs werden akzeptiert

## Ergebnis

| Metrik | Vorher (LLM) | Nachher (Dual-Mode) |
|---|---|---|
| Produkt-Karten auf Seite | 1-14 (LLM-limitiert) | **120** (alle erfasst) |
| Einzigartige Produkte | 1 | **102** (18 Otto-interne Dups) |
| Mit Preis | ~0% | **100%** |
| Mit URL | falsch (Platzhalter) | **86%** |
| Mit Reviews | 0% | **~70%** |
| Mit Bild | 0% | **100%** |
| Dauer/Seite | 50-110s | **~12-15s** |
| Credits/Seite | ~1 (aber kaputt) | **~6** |

## Files Touched
- `marketradar/app/scrapers/otto.py` — Komplett-Umbau: LLM-Extract → Dual-Mode Markdown-Parsing

## Status: DONE

## Next Steps
- Multi-Page-Test: `page_limit > 1` testen um zu prüfen ob Pagination korrekt funktioniert
- Die ~15% Produkte ohne URL sind gesponserte Listings — bei Bedarf könnte man die URLs über Product-Slug-Konstruktion ergänzen
