# General Markdown Product Parser

**Datum:** 2026-03-18  
**Status:** ✅ Abgeschlossen  
**Ticket/Ziel:** Shared Markdown-Parser für alle Firecrawl-Scraper — ersetzt LLM-Extract

---

## Problem

Alle Firecrawl-basierten Scraper nutzten den LLM-Extract-Modus (`formats: ["markdown", "extract"]`)
mit einem JSON-Schema. Dieses Verfahren hat eine **Context-Window-Limitation**: bei Seiten mit
vielen Produkten (z.B. 120 bei Otto) wurden nur 4–14 Produkte extrahiert.

**Betroffene Scraper:**
| Scraper | Datei | Problem |
|---------|-------|---------|
| Otto DE | `scrapers/otto.py` | 1 von 120 Produkten (bereits gefixt, jetzt refactored) |
| Shop Apotheke | `scrapers/shop_apotheke.py` | Potentiell unvollständig |
| REWE DE | `scrapers/rewe.py` | Potentiell unvollständig |
| Firecrawl Search | `scrapers/firecrawl_search.py` | Potentiell unvollständig |

**Nicht betroffen:** Amazon, eBay, Google Shopping, Google Search (nutzen SerpApi mit strukturiertem JSON).

---

## Lösung

### Neues Shared-Modul: `shared/markdown_product_parser.py`

Stellt 5 Funktionen bereit, die alle Firecrawl-Scraper nutzen:

| Funktion | Zweck |
|----------|-------|
| `parse_products_from_markdown()` | Link-basiert: `[name](url)` + naheliegende Preise/Bewertungen |
| `parse_image_blocks()` | Image-Block: `![name](img_url)` + Preisdaten (für JS-Rendering) |
| `parse_link_urls()` | URL-Map: `name_key → url` aus Markdown-Links |
| `merge_products_with_urls()` | 3-Stufen-Fuzzy-Merge (exakt → Substring → Wort-Überlappung) |
| `scrape_page_markdown()` | Firecrawl-Aufruf: nur Markdown, kein LLM-Extract |

### Regex-Patterns (generisch für EUR-Shops):
- **Preise:** `(\d+[.,]\d{2})\s*€` — erkennt `19,99 €`, `ab 19,99 €`
- **Alte Preise:** `UVP/statt/vorher` + Preismuster
- **Bewertungen:** `(\d[.,]\d)/5` oder `★ 4.5`
- **Review-Count:** `(46)`, `(714 Bewertungen)`
- **Produkt-URLs:** Domain-Filter + Navigations-Blocklist

### Scraper-Änderungen:

| Scraper | Modus | Änderung |
|---------|-------|----------|
| **Otto** | Dual-Mode (JS + Static + Merge) | Eigene Parse/Merge-Methoden → Shared-Funktionen |
| **Shop Apotheke** | Link-Parsing (Static) | LLM-Extract → `parse_products_from_markdown()` |
| **REWE** | Link-Parsing (Static) | LLM-Extract → `parse_products_from_markdown()` |
| **Firecrawl Search** | Link-Parsing (Static/JS) | LLM-Extract → `parse_products_from_markdown()` |

### Vorteile:
- **Vollständigkeit:** Alle Produkte werden gefunden (kein Context-Window-Limit)
- **Kosten:** Kein LLM-Extract nötig → weniger Firecrawl-Credits
- **Wartbarkeit:** Gemeinsame Logik an einer Stelle
- **Determinismus:** Regex-basiert, keine LLM-Halluzinationen

---

## Geänderte Dateien

| Datei | Aktion |
|-------|--------|
| `marketradar/app/shared/markdown_product_parser.py` | **NEU** — Shared Parser-Modul (5 Funktionen) |
| `marketradar/app/scrapers/firecrawl_base.py` | **NEU** — Basisklasse für Firecrawl-Scraper |
| `marketradar/app/scrapers/otto.py` | Refactored → nutzt Shared-Funktionen |
| `marketradar/app/scrapers/shop_apotheke.py` | Komplett → erbt von `FirecrawlBaseScraper` (~35 Zeilen) |
| `marketradar/app/scrapers/rewe.py` | Komplett → erbt von `FirecrawlBaseScraper` (~35 Zeilen) |
| `marketradar/app/scrapers/firecrawl_search.py` | LLM-Extract entfernt → Markdown-Parsing |

---

## Zukunftssicherheit: FirecrawlBaseScraper

Neue Firecrawl-Scraper benötigen nur **~20 Zeilen Code**:

```python
class NeuerShopScraper(FirecrawlBaseScraper):
    SCRAPER_KEY = "neuer_shop"
    SCRAPER_NAME = "Neuer Shop"
    DOMAIN = "www.neuershop.de"

    @staticmethod
    def _build_search_url(query: str, page: int = 1) -> str:
        encoded = quote(query, safe="")
        url = f"https://www.neuershop.de/suche?q={encoded}"
        if page > 1:
            url += f"&page={page}"
        return url

registry.register(NeuerShopScraper.SCRAPER_KEY, NeuerShopScraper)
```

Die Basisklasse stellt automatisch bereit:
- Firecrawl API-Init
- Seitenweises Scraping mit Markdown-Parsing
- URL-Dedup
- Produkt-Konvertierung (überschreibbar via `_to_scraped_product` / `_extra_data`)
- set_max_pages / _max_pages

---

## Entfernte Elemente

- `_PRODUCT_EXTRACT_SCHEMA` in shop_apotheke.py, rewe.py, firecrawl_search.py
- `_parse_extract_result()` in shop_apotheke.py, rewe.py, firecrawl_search.py
- Private Parse/Merge-Methoden in otto.py (`_parse_image_blocks`, `_parse_link_urls`, `_merge_js_and_urls`, `_get_markdown`)
- Eigene Regex-Patterns in otto.py (`_IMG_BLOCK_RE`, `_PRICE_RE`, `_REVIEW_COUNT_RE`, `_LINK_RE`)

---

## Fix: Bilder + Merge-Qualität

### Problem 1: Platzhalter-Bilder statt echten Produktbildern
Otto lazy-loaded Produktbilder — Firecrawl erfasst im Markdown nur den Platzhalter
`lh_platzhalter_ohne_abbildung`. Fix:
- `scrape_page_markdown()` um `include_html=True` erweitert
- `extract_images_from_html()` extrahiert `data-src`/`data-srcset` Attribute
- `is_placeholder_image()` filtert bekannte Platzhalter-URLs
- Otto-Scraper ersetzt Platzhalter durch echte Bild-URLs aus dem HTML

### Problem 2: 151 statt 120 Produkte (51 ohne Preis)
Ursache: Ungematchte URLs wurden als eigene Produkte ohne Preisdaten angehängt.
Fix:
- `merge_products_with_urls()` hängt URL-only-Produkte NICHT mehr an
- **Stufe 4: URL-Slug-Matching** hinzugefügt (Umlaut→ASCII, Sonderzeichen→Bindestriche)
- Test: 6/6 zuvor unmatchbare Produkte werden korrekt zugeordnet
