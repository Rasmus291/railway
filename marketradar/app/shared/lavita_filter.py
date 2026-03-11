"""LaVita-spezifischer Keyword-Filter (zweistufig).

**Stufe 1 – Suchbegriffe (SEARCH_KEYWORDS):**
    Die Keywords nach denen auf Google Shopping / Amazon gesucht wird.

**Stufe 2 – Produktfilter (PRODUCT_FILTER_KEYWORDS):**
    Nur Produkte die mindestens eines dieser Wörter im Namen/Kategorie
    enthalten, werden behalten.  Damit fallen z.B. Tabletten und Kapseln
    raus und es bleiben nur flüssige Konzentrate übrig.

Wird automatisch beim App-Start in die Filter-Pipeline eingehängt.
"""

from __future__ import annotations

import logging
import re

from marketradar.app.scrapers.dataclasses import ScrapedProduct

logger = logging.getLogger(__name__)

# ── Stufe 1: Suchbegriffe ────────────────────────────────────────────
# Diese Keywords werden als Suchquery an die Scraper übergeben.
# Generische Begriffe werden mit "flüssig" kombiniert um irrelevante
# Tabletten/Kapseln von vornherein zu reduzieren.
SEARCH_KEYWORDS: list[str] = [
    "Mikronährstoffkonzentrat",
    "LaVita Konzentrat",
    "Vitalstoffdrink",
    "Vitalstoffkonzentrat",
    "Multivitamin flüssig",
    "Multinährstoff Konzentrat",
    "Nahrungsergänzung flüssig Konzentrat",
    "Vitamin Saftkonzentrat",
    "Immunsystem Drink flüssig",
    "Daily Essentials flüssig",
    "All-in-One Supplement flüssig",
    "Fruchtsaftkonzentrat Vitamine",
]

# ── Stufe 2: Produktfilter-Keywords ──────────────────────────────────
# Ergebnisse müssen mindestens eines dieser Wörter enthalten.
# Ziel: Nur flüssige Produkte / Konzentrate behalten, Tabletten und
# Kapseln aussortieren.
PRODUCT_FILTER_KEYWORDS: list[str] = [
    # Produktform
    "flüssig",
    "liquid",
    "konzentrat",
    "saft",
    "drink",
    "sirup",
    "tropfen",
    "tonikum",
    "elixier",
    "tonic",
    # Inhalt
    "mikronährstoff",
    "vitalstoff",
    "fruchtsaftkonzentrat",
    "ernährung",
    "vitaminkonzentrat",
    "immunsaft",
    "immun saft",
    # Brand
    "LaVita",
]

# ── Stufe 3: Blockliste (Ausschluss) ────────────────────────────────
# Produkte die eines dieser Wörter enthalten, werden IMMER entfernt,
# auch wenn sie einen positiven Keyword-Match haben.
BLOCKLIST_KEYWORDS: list[str] = [
    # Fitness / Sport
    "Bodylab",
    "Best Body",
    "NUTRIFY",
    "Fitness",
    "Sportgetränk",
    "Low Carb",
    "L-Carnitin",
    "Protein",
    "Whey",
    "BCAA",
    "Creatine",
    "Zero Drink",
    "Vital Drink Zerop",
    "Zuckerersatz",
    # Beauty
    "Hyaluron",
    # Tierprodukte
    "St Hippolyt",
    "Stiefel",
    "Pferd",
    "Hund",
    "Katze",
    # Sonstiges
    "Dosierpumpe",
    "Sirup 1:80",
    "YO Sirup",
    "Gourmet24",
]

# Pre-compiled regex patterns (case-insensitive)
_search_pattern: re.Pattern[str] = re.compile(
    "|".join(re.escape(kw) for kw in SEARCH_KEYWORDS),
    re.IGNORECASE,
)

_product_filter_pattern: re.Pattern[str] = re.compile(
    "|".join(re.escape(kw) for kw in PRODUCT_FILTER_KEYWORDS),
    re.IGNORECASE,
)

_blocklist_pattern: re.Pattern[str] = re.compile(
    "|".join(re.escape(kw) for kw in BLOCKLIST_KEYWORDS),
    re.IGNORECASE,
)


def matches_search_keywords(product: ScrapedProduct) -> bool:
    """Return True if the product matches any search keyword (Stufe 1)."""
    text = f"{product.name} {product.category}"
    return bool(_search_pattern.search(text))


def matches_product_filter(product: ScrapedProduct) -> bool:
    """Return True if the product matches any product-filter keyword (Stufe 2)."""
    text = f"{product.name} {product.category}"
    return bool(_product_filter_pattern.search(text))


def is_blocklisted(product: ScrapedProduct) -> bool:
    """Return True if the product matches any blocklist keyword (Stufe 3)."""
    text = f"{product.name} {product.category}"
    return bool(_blocklist_pattern.search(text))


def lavita_keyword_filter(products: list[ScrapedProduct]) -> list[ScrapedProduct]:
    """Dreistufiger Filter: Positiv-Match → Blockliste → Ergebnis."""
    # Stufe 2: Nur relevante Produkte behalten
    relevant = [p for p in products if matches_product_filter(p)]
    # Stufe 3: Blockliste anwenden
    result = [p for p in relevant if not is_blocklisted(p)]

    removed = len(products) - len(result)
    if removed:
        logger.info(
            "LaVita-Filter: %d von %d Produkten entfernt (nicht relevant)",
            removed, len(products),
        )
    return result
