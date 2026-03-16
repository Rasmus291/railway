"""Word commonality classifier for product name analysis.

Classifies words in product titles as either:
- **common** (generic, descriptive) — e.g. "Vitamin", "Saft", "für", "Kinder"
- **distinctive** (unique, likely brand/product names) — e.g. "LaVita", "Sanostol", "Rotbäckchen"

Uses a two-layer approach:
1. **Static stop-words**: known generic words in health/supplement/food domain
2. **Heuristic rules**: capitalization patterns, word length, character composition

Usage:
    from marketradar.app.shared.word_classifier import classify_words, extract_distinctive_words

    words = classify_words("Sanostol Multi-Vitamine Für Kinder ab 3 Jahren")
    # → {"Sanostol": "distinctive", "Multi-Vitamine": "common", "Für": "common", ...}

    distinctive = extract_distinctive_words("Sanostol Multi-Vitamine Für Kinder")
    # → ["Sanostol"]
"""

from __future__ import annotations

import re
from functools import lru_cache

# ═══════════════════════════════════════════════════════════════════════
# COMMON / GENERIC WORDS (German health/supplement/food domain)
# These words are generic descriptors, NOT brand or product identifiers.
# ═══════════════════════════════════════════════════════════════════════

_COMMON_WORDS: frozenset[str] = frozenset(w.lower() for w in [
    # ── German function words ──
    "der", "die", "das", "den", "dem", "des", "ein", "eine", "einer", "eines",
    "für", "fuer", "mit", "und", "oder", "von", "vom", "zum", "zur", "aus", "bei",
    "nach", "über", "ueber", "unter", "ohne", "bis", "ab", "an", "auf", "in", "im",
    "als", "wie", "so", "zu", "nicht",

    # ── Product form / type ──
    "vitamin", "vitamine", "multi-vitamin", "multi-vitamine", "multivitamin",
    "multivitamine", "mineralstoff", "mineralstoffe", "spurenelement",
    "spurenelemente", "mikronährstoff", "mikronährstoffe", "nahrungsergänzung",
    "nahrungsergänzungsmittel", "supplement", "supplements",
    "saft", "säfte", "sirup", "tropfen", "konzentrat", "extrakt", "elixier",
    "tonikum", "tonic", "drink", "getränk", "getränke", "fruchtgetränk",
    "tabletten", "kapseln", "pulver", "brausetabletten", "filmtabletten",
    "weichkapseln", "hartkapseln", "dragees",
    "creme", "gel", "salbe", "spray", "lösung", "emulsion",

    # ── Size / quantity words ──
    "ml", "mg", "g", "kg", "liter", "stück", "stk", "pack", "packung",
    "doppelpack", "vorratspack", "sparpack", "großpackung", "multipack",
    "portion", "portionen", "beutel", "sachets", "ampullen", "flaschen",
    "probierpackung", "probierpack", "reisegröße",

    # ── Numeric + multiplier ──
    "er", "fach", "plus",

    # ── Health/body descriptors ──
    "gesund", "gesundes", "gesundheit", "immunsystem", "immun", "abwehr",
    "energie", "vitalität", "vital", "aktiv", "balance", "wohlbefinden",
    "kinder", "erwachsene", "frauen", "männer", "schwangerschaft",
    "haut", "haare", "nägel", "knochen", "gelenke", "muskeln",
    "augen", "herz", "leber", "verdauung", "darm", "stoffwechsel",
    "blut", "eisen", "zink", "calcium", "magnesium", "jod", "selen",
    "folsäure", "biotin", "omega", "coenzym",

    # ── Quality / marketing descriptors ──
    "bio", "vegan", "vegetarisch", "glutenfrei", "laktosefrei",
    "natürlich", "pflanzlich", "hochdosiert", "premium", "original",
    "forte", "complex", "komplex", "complete", "depot", "langzeit",
    "system", "basic", "advanced", "classic",
    "100%", "rein", "pur", "natur",
    "neu", "neue", "neues",

    # ── Fruit / ingredient descriptors ──
    "apfel", "orange", "zitrone", "traube", "himbeere", "erdbeere",
    "ananas", "maracuja", "mango", "acerola", "sanddorn", "granatapfel",
    "obst", "gemüse", "frucht", "früchte", "beere", "beeren",
    "ingwer", "kurkuma", "aloe", "vera",

    # ── Common adjectives ──
    "rot", "roter", "rotes", "mild", "milder", "mildes",
    "stark", "starke", "starkes", "extra", "super",

    # ── Common suffixes/forms ──
    "ie", "ung", "tion", "ismus",

    # ── English generic words ──
    "vitamin", "vitamins", "multi", "complex", "complete", "health",
    "energy", "immune", "active", "natural", "organic", "vegan",
    "plus", "pro", "max", "ultra",

    # ── Packaging/commerce ──
    "flasche", "tube", "dose", "glas", "karton",
    "stärkt", "unterstützt", "fördert", "enthält",
    "tägliche", "täglicher", "einnahme", "dosierung",
    "geschmack", "aroma",

    # ── Product line / marketing (English & German) ──
    "family", "mini", "shot", "shots", "one", "elements",
    "essence", "refresh", "reload", "probierpaket",
    "immunstark", "immunschutz", "kraftpaket",

    # ── Comparative / linking words ──
    "mehr", "alle", "jede", "jeder", "jedes", "andere", "weitere",

    # ── Commonly compound-ed descriptors ──
    "wohlfühlen", "wohlbefinden", "wohlgefühl",
    "fruchtgehalt", "fruchtsaft", "fruchtsaftgetränk",
    "trinkampullen", "trinkfläschchen",
    "multivitaminsaft", "vitaminsaft", "gemüsesaft", "fruchtsaftkonzentrat",
    "vitalstoffkonzentrat", "vitalkomplex", "vitalformel",
    "eisenformel", "eisentrunk",
    "immunformel", "immuntrunk",
    "formel", "trunk",
])

# ═══════════════════════════════════════════════════════════════════════
# GERMAN COMPOUND WORD DETECTION
# ═══════════════════════════════════════════════════════════════════════

# Common stems that appear in German compound words.
# If a word is built from these stems, it is generic, not a brand.
_COMMON_STEMS: tuple[str, ...] = (
    "vitamin", "mineral", "nähr", "stoff", "saft", "sirup",
    "konzentrat", "extrakt", "komplex", "formel", "trunk",
    "tablette", "kapsel", "pulver", "dragee",
    "frucht", "obst", "gemüse", "beere",
    "gesund", "vital", "immun", "aktiv", "energie",
    "eisen", "zink", "calcium", "magnesium",
    "kinder", "pflanz", "natur", "bio",
    "wohl", "gefühl", "fühlen",
    "getränk", "drink", "trank",
    "multi", "hoch", "dosier",
    "stark", "schutz", "kraft", "paket", "kick",
    "reload", "refresh", "probier",
    "leben", "elixier",
)

# ═══════════════════════════════════════════════════════════════════════
# CLASSIFIER
# ═══════════════════════════════════════════════════════════════════════

# Pattern for pure numbers or number+unit combos
_NUMBER_RE = re.compile(r"^\d+([.,]\d+)?$")
_NUMBER_UNIT_RE = re.compile(r"^\d+([.,]\d+)?\s*(ml|mg|g|kg|l|stk?|st\.?)$", re.IGNORECASE)


def _contains_common_stems(word: str, min_stems: int = 2) -> bool:
    """Check if a word contains multiple common stems (German compound word).

    German forms compound words by gluing stems together:
    "Multivitaminsaft" = multi + vitamin + saft (3 stems → common)
    "Vitalstoffkonzentrat" = vital + stoff + konzentrat (3 stems → common)
    """
    w = word.lower()
    if len(w) < 8:  # Compounds are typically longer
        return False
    found = sum(1 for stem in _COMMON_STEMS if stem in w)
    return found >= min_stems


def is_common_word(word: str) -> bool:
    """Return True if the word is a generic/common term (not a brand or product name)."""
    w = word.strip().lower()

    # Empty or very short (1-2 chars) → always common
    if len(w) <= 2:
        return True

    # Numbers
    if _NUMBER_RE.match(w):
        return True
    if _NUMBER_UNIT_RE.match(w):
        return True

    # In static common words list
    if w in _COMMON_WORDS:
        return True

    # Remove trailing punctuation for comparison
    cleaned = re.sub(r"[®™©.,;:!?]+$", "", w)
    if cleaned in _COMMON_WORDS:
        return True

    # German compound words: if the word contains ≥2 common stems → generic
    if _contains_common_stems(w):
        return True

    return False


def is_distinctive_word(word: str) -> bool:
    """Return True if the word likely represents a brand or unique product name.

    Heuristics for distinctive words:
    - Not in the common words list
    - At least 3 characters long
    - Capitalized or unusual spelling patterns (CamelCase, ALL CAPS, etc.)
    - Contains unusual character combinations not typical for German
    """
    if is_common_word(word):
        return False

    w = word.strip()
    if len(w) < 3:
        return False

    # Registered trademark or special characters → brand
    if any(c in w for c in "®™©"):
        return True

    # Unusual capitalization patterns are strong brand indicators:
    # ALL CAPS: "RABENHORST", "NUTRIFY"
    if w.isupper() and len(w) >= 3:
        return True

    # CamelCase or internal uppercase: "LaVita", "ActiveOne", "DocMorris"
    if any(c.isupper() for c in w[1:]) and not w.isupper():
        return True

    # Starts with capital and is not a common word → likely brand
    if w[0].isupper():
        return True

    return False


def classify_words(text: str) -> dict[str, str]:
    """Classify each word in text as 'common' or 'distinctive'.

    Returns:
        {word: "common"|"distinctive"} for each word in the text.
    """
    words = re.findall(r"\S+", text)
    result = {}
    for word in words:
        clean = re.sub(r"[.,;:!?()]+$", "", word)
        clean = re.sub(r"^[.,;:!?()+]+", "", clean)
        if not clean:
            continue
        if is_distinctive_word(clean):
            result[clean] = "distinctive"
        else:
            result[clean] = "common"
    return result


def extract_distinctive_words(text: str) -> list[str]:
    """Extract all distinctive (likely brand/product) words from text.

    Returns a list of words classified as distinctive, in order of appearance.
    Useful for brand extraction and product identity comparison.
    """
    classified = classify_words(text)
    return [w for w, c in classified.items() if c == "distinctive"]


@lru_cache(maxsize=1024)
def distinctive_word_overlap(name_a: str, name_b: str) -> float:
    """Compute the overlap of distinctive words between two product names.

    Returns a score between 0.0 and 1.0:
    - 1.0 = all distinctive words are shared
    - 0.0 = no distinctive words in common (or no distinctive words at all)

    This is useful for comparing product identity: if both names share
    the same unusual/brand words, they're likely the same product.
    """
    words_a = set(w.lower() for w in extract_distinctive_words(name_a))
    words_b = set(w.lower() for w in extract_distinctive_words(name_b))

    if not words_a and not words_b:
        return 0.0
    if not words_a or not words_b:
        return 0.0

    intersection = words_a & words_b
    union = words_a | words_b

    return len(intersection) / len(union) if union else 0.0
