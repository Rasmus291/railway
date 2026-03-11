"""Automatische Kategorisierung von Produkten nach Darreichungsform.

Erkennt anhand des Produktnamens ob es sich um ein flüssiges Produkt,
Pulver, Kapseln, Tabletten etc. handelt und setzt die ``category``
auf dem ScrapedProduct entsprechend.
"""

from __future__ import annotations

import re

from marketradar.app.scrapers.dataclasses import ScrapedProduct

# ── Kategorien mit zugehörigen Erkennungswörtern ────────────────────
# Reihenfolge ist wichtig: erste Treffer gewinnt.
CATEGORY_RULES: list[tuple[str, list[str]]] = [
    ("Flüssig / Konzentrat", [
        "konzentrat", "flüssig", "liquid", "saft", "juice",
        "tropfen", "drops", "tonic", "tonikum", "elixier",
        "elixir", "sirup", "syrup", "drink", "shot",
        "ampulle", "ampullen", "trinkampulle",
        "flüssigkeit zum einnehmen", "ml flüssigkeit",
    ]),
    ("Pulver", [
        "pulver", "powder", "shake", "smoothie",
    ]),
    ("Kapseln", [
        "kapsel", "kapseln", "capsule", "capsules",
        "softgel", "softgels",
    ]),
    ("Tabletten", [
        "tablette", "tabletten", "tablet", "tablets",
        "dragee", "dragees", "lutschtablette",
        "brausetablette", "kautablette",
    ]),
    ("Gel / Creme", [
        "gel", "creme", "cream", "salbe", "ointment",
    ]),
    ("Spray", [
        "spray", "nasenspray", "mundspray",
    ]),
]

# Pre-compile patterns for each category
_compiled_rules: list[tuple[str, re.Pattern[str]]] = [
    (
        category,
        re.compile("|".join(re.escape(kw) for kw in keywords), re.IGNORECASE),
    )
    for category, keywords in CATEGORY_RULES
]


def detect_category(product_name: str) -> str:
    """Return the product form category based on keyword matching.

    Returns ``"Sonstiges"`` if no category matches.
    """
    for category, pattern in _compiled_rules:
        if pattern.search(product_name):
            return category
    return "Sonstiges"


def categorize_product(product: ScrapedProduct) -> ScrapedProduct:
    """Set the ``category`` field based on the product name."""
    product.category = detect_category(product.name)
    return product


def categorize_products(products: list[ScrapedProduct]) -> list[ScrapedProduct]:
    """Categorize all products in-place and return the list."""
    for p in products:
        categorize_product(p)
    return products
