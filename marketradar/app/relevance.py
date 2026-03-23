"""Product relevance scoring for LaVita competitive analysis.

Scores products based on weighted keyword signals to separate relevant
competitors (liquid multi-supplements, micronutrient concentrates) from
noise (toilets, furniture, clothing) and generic hits (random juices).

Keywords are grouped into tiers:
  * **Tier 3 (+3)** — Very LaVita-specific (liquid concentrates, direct competitors)
  * **Tier 2 (+2)** — Strong supplement indicators (vitamins, minerals, capsules)
  * **Tier 1 (+1)** — Weak positive signal (generic health/nature terms)
  * **Negative (-2)** — Clearly irrelevant (sanitär, möbel, kleidung)

Usage:
    from marketradar.app.relevance import score_product, is_relevant

    score = score_product(product_name, product_category)
    relevant = is_relevant(product_name, product_category)
"""

from __future__ import annotations

import re

# ── Tier 3: Very LaVita-specific (+3 each) ──────────────────────────
# Direct competitors, liquid multi-supplements, concentrate products

_TIER3_KEYWORDS: list[str] = [
    # LaVita-spezifische Produktform
    "mikronährstoffkonzentrat", "vitalstoffkonzentrat",
    "nährstoffkonzentrat", "saftkonzentrat",
    "mikronährstoff", "vitalstoff",
    # Direkte Wettbewerber
    "orthomol", "juice plus", "fitline", "cellagon",
    "regulatpro", "lebenskraftpur",
    "sunday natural", "feel natural",
    "dr. wolz", "dr.wolz", "drwolz",
]

# ── Tier 2: Strong supplement indicators (+2 each) ──────────────────
# Vitamins, minerals, supplement forms, known brands

_TIER2_KEYWORDS: list[str] = [
    # Supplement-Formen
    "nahrungsergänzung", "supplement", "multivitamin", "multimineral",
    "komplex", "complex", "vitalkomplex",
    # Spezifische Inhaltsstoffe
    "vitamin d", "vitamin c", "vitamin b", "b12",
    "folsäure", "omega", "coenzym", "q10",
    "probiotik", "präbiotik",
    # Bekannte Supplement-Marken
    "nature love", "natural elements", "naturtreu",
    "gloryfeel", "nutri-plus",
    "doppelherz", "centrum", "abtei", "tetesept",
    "taxofit", "salus", "rabenhorst", "cellavita",
]

# ── Tier 1: Weak positive signals (+1 each) ─────────────────────────
# Generic health/nature terms — could be relevant, could be random

_TIER1_KEYWORDS: list[str] = [
    # Allgemeine Begriffe
    "vitamin", "mineral", "nährstoff",
    "extrakt", "tropfen", "elixier", "tinktur",
    "tabletten", "trinkampullen", "brausetabletten",
    "presslinge", "dragees",
    # Gesundheit & Wirkung
    "immunsystem", "vitalität", "energie", "gesundheit",
    "stoffwechsel", "bioverfügbar", "antioxidant",
    "abwehrkräfte", "wohlbefinden",
    # Inhaltsstoffe (einzeln, unspezifisch)
    "eisen", "zink", "selen", "magnesium", "kalzium", "calcium",
    "curcuma", "kurkuma",
    # Natur
    "superfood", "bio", "pflanzlich", "vegan", "natürlich",
    "kräuter", "heilpflanz",
    # Description-Keywords für automatische Erkennung
    "20 ml", "25 ml", "50 ml", "100 ml",
    "sekundäre pflanzenstoffe", "zutaten", "wertvollen zutaten",
    "tagesdosis", "tägliche dosis",
    # Marken (schwächere Signale)
    "kneipp", "metabolic",
]

# ── Negative signals — products very UNLIKELY to be competitors ──

_NEGATIVE_KEYWORDS: list[str] = [
    # Sanitär
    "wc", "toilette", "waschbecken", "dusch-wc", "spülkasten",
    "vorwandelement", "urinal", "bidet",
    # Möbel
    "bürostuhl", "chefsessel", "couchtisch", "schreibtisch",
    "regal", "schrank", "bett", "sofa", "sessel",
    "arbeitsplatte", "textilbox",
    # Kleidung
    "trachtenbody", "leinenweste", "bluse", "kleid",
    "hose", "jacke",
    # Bau / Haus
    "kaminofen", "fliese", "mosaik", "wandspiegel",
    "ersatzfliese", "laminat",
    # Reinigung / Haushalt
    "reiniger", "reinigungsmittel", "putzmittel",
    "spülmittel", "waschmittel", "entkalker",
    # Getränke / Lebensmittel (keine NEM)
    "capri sun", "capri-sun", "hohes c", "granini",
    "valensina", "tropicana", "albi", "beckers bester",
    "limonade", "eistee", "energydrink", "energy drink",
    # Sonstiges
    "biscuit", "keks",
]

# Compile patterns for performance
_TIER3_PATTERN = re.compile(
    "|".join(re.escape(kw) for kw in _TIER3_KEYWORDS), re.IGNORECASE,
)
_TIER2_PATTERN = re.compile(
    "|".join(re.escape(kw) for kw in _TIER2_KEYWORDS), re.IGNORECASE,
)
_TIER1_PATTERN = re.compile(
    "|".join(re.escape(kw) for kw in _TIER1_KEYWORDS), re.IGNORECASE,
)
_NEG_PATTERN = re.compile(
    "|".join(re.escape(kw) for kw in _NEGATIVE_KEYWORDS), re.IGNORECASE,
)

# ── Non-liquid forms — cap score at STRENG threshold ─────────────────
# Products in these forms are still relevant (Normal/Streng), but
# NOT direct LaVita competitors (Sehr streng) since LaVita is liquid.

_NON_LIQUID_FORMS: list[str] = [
    "kapseln", "tabletten", "pulver", "presslinge",
    "dragees", "brausetabletten", "granulat",
    "gummibärchen", "gummies", "fruchtgummi",
]

_NON_LIQUID_PATTERN = re.compile(
    "|".join(re.escape(kw) for kw in _NON_LIQUID_FORMS), re.IGNORECASE,
)

_SEHR_STRENG_CAP = 3  # max score for non-liquid products

# ── Powder forms — always cap at STRENG threshold ───────────────────
# Explicit powder products should never be classified as Sehr streng,
# even if they contain liquid-like wording in title/category.

_POWDER_FORMS: list[str] = [
    "pulver", "getränkepulver", "getraenkepulver",
]

_POWDER_PATTERN = re.compile(
    "|".join(re.escape(kw) for kw in _POWDER_FORMS), re.IGNORECASE,
)

# ── Liquid-primary signals — exempt bundles from non-liquid cap ──────
# If a product name has BOTH a reliable liquid indicator AND a non-liquid
# form keyword, it is likely a bundle (e.g. "480 ml Konzentrat & 30 vegane
# Kapseln"). In that case the non-liquid cap is skipped.
# We only use STRONG / unambiguous signals here: an explicit ml volume,
# "flüssig" or "liquid" — to avoid false positives from ambiguous words
# like "konzentrat" which can also describe capsule concentrations.

_LIQUID_PRIMARY_SIGNALS: list[str] = [
    r"\d+\s*ml",   # numeric ml volume → always liquid (e.g. "480 ml")
    "flüssig",
    "liquid",
    "saft",
    "drink",
    "trunk",
    "tropfen",
]

_LIQUID_PRIMARY_PATTERN = re.compile(
    "|".join(_LIQUID_PRIMARY_SIGNALS), re.IGNORECASE,
)

# ── Unit forms — cap at STRENG threshold ─────────────
# Products in "Stück" (piece/unit) form are often broad assortments
# and should not be classified as direct LaVita competitors (very liquid).

_UNIT_FORMS: list[str] = [
    "stück", "stueck",
]

_UNIT_PATTERN = re.compile(
    "|".join(re.escape(kw) for kw in _UNIT_FORMS), re.IGNORECASE,
)

# ── Non-product types — cap at SEHR_LOCKER level ────────────────────
# Books, accessories, etc. are never relevant competitors.

_NON_PRODUCT_FORMS: list[str] = [
    # Bücher
    "buch", "taschenbuch", "ratgeber", "hardcover", "paperback",
    "kochbuch", "arbeitsbuch",
    # Getränke-Marken (keine NEM)
    "capri sun", "capri-sun", "hohes c", "granini",
    "valensina", "tropicana", "albi", "beckers bester",
]

_NON_PRODUCT_PATTERN = re.compile(
    "|".join(re.escape(kw) for kw in _NON_PRODUCT_FORMS), re.IGNORECASE,
)

_SEHR_LOCKER_CAP = -1  # max score for non-product items (books etc.)


# ── Pet products — cap at SEHR_LOCKER level ────────────────────────
# Tier-/Haustierprodukte sind keine direkten LaVita-Konkurrenten.

_PET_PRODUCT_SIGNALS: list[str] = [
    "katze", "katzen", "kater",
    "hund", "hunde", "welpe", "welpen",
    "haustier", "haustiere", "pet", "pets",
    "tierart", "rasse_empfehlung", "tierbedarf", "tiernahrung",
]

_PET_PRODUCT_PATTERN = re.compile(
    "|".join(re.escape(kw) for kw in _PET_PRODUCT_SIGNALS), re.IGNORECASE,
)

_PET_PRODUCT_CAP = -1  # max score for pet products


# ── Topical cosmetics — cap at SEHR_LOCKER level ───────────────────
# Haut-/Gesichtspflege kann starke Vitamin-Signale enthalten (z. B.
# "Vitamin C"), ist aber kein trinkbares NEM und daher kein LaVita-
# Konkurrent. Statt einzelne Marken/Produkte zu blacklisten, greifen
# wir hier über Formtyp-Signale.

_TOPICAL_COSMETIC_SIGNALS: list[str] = [
    "gesichtscreme", "tagescreme", "nachtcreme", "augencreme",
    "feuchtigkeitscreme", "hautcreme", "creme",
    "gesichtspflege", "hautpflege", "bodylotion", "lotion",
    "serum", "anti-aging", "anti aging", "retinol",
    "niacinamid", "cleanser", "peeling", "gesichtsmaske",
    "shampoo", "conditioner",
]

_TOPICAL_COSMETIC_PATTERN = re.compile(
    "|".join(re.escape(kw) for kw in _TOPICAL_COSMETIC_SIGNALS),
    re.IGNORECASE,
)

# Deutlich orale NEM-Signale, damit "Beauty Drink" o. ä. nicht
# fälschlich als Kosmetik abgedeckelt wird.
_ORAL_SUPPLEMENT_SIGNALS: list[str] = [
    "nahrungsergänzung", "nahrungsergaenzung", "zum trinken",
    "trinkampullen", "tagesdosis", "oral",
    r"\d+\s*ml", "saft", "drink", "flüssig", "fluessig", "tropfen",
]

_ORAL_SUPPLEMENT_PATTERN = re.compile(
    "|".join(_ORAL_SUPPLEMENT_SIGNALS),
    re.IGNORECASE,
)

_TOPICAL_COSMETIC_CAP = -1


def score_product(name: str, category: str = "", description: str = "") -> int:
    """Score a product's relevance to the LaVita competitive landscape.

    Returns an integer score:
      * **≥ 3** → very likely a LaVita competitor
      * **≥ 1** → probably relevant
      * **0** → neutral / uncertain
      * **< 0** → likely irrelevant

    Tier 3 keywords add +3, Tier 2 add +2, Tier 1 add +1.
    Negative keywords subtract -2 each.
    
    Args:
        name: Product name
        category: Product category / form (e.g. "Flüssig / Konzentrat")
        description: Scraped product description (e.g. from website)
    """
    text = f"{name} {category} {description}".strip()
    if not text:
        return 0

    # Form-/Typ-Caps sollen sich primär auf Produktnamen + Kategorie beziehen.
    # Sonst deckeln Form-Wörter in langen Fließtexten (z. B. "... leichter als Kapseln")
    # fälschlich stark relevante Flüssig-Produkte.
    cap_text = f"{name} {category}".strip()

    # Unique matches only — prevents double-counting when a keyword
    # appears in both the name and the category, or when a brand like
    # "cellavita" matches as a substring of "cellavital".
    t3 = len(set(m.lower() for m in _TIER3_PATTERN.findall(text)))
    t2 = len(set(m.lower() for m in _TIER2_PATTERN.findall(text)))
    t1 = len(set(m.lower() for m in _TIER1_PATTERN.findall(text)))
    neg = len(set(m.lower() for m in _NEG_PATTERN.findall(text)))

    score = (t3 * 3) + (t2 * 2) + (t1 * 1) - (neg * 2)

    # Cap non-liquid forms: they pass Normal/Streng but not Sehr streng.
    # Exception: if the name/category also contains a liquid-primary signal
    # (e.g. "480 ml Konzentrat") it is a bundle — primary product is liquid,
    # so we skip the cap and let the full score stand.
    is_liquid_primary = bool(_LIQUID_PRIMARY_PATTERN.search(cap_text))
    if _NON_LIQUID_PATTERN.search(cap_text) and not is_liquid_primary:
        score = min(score, _SEHR_STRENG_CAP)

    # Powder products are always capped at Streng, regardless of other signals.
    if _POWDER_PATTERN.search(cap_text):
        score = min(score, _SEHR_STRENG_CAP)

    # Cap unit forms (Stück): at most Streng  
    if _UNIT_PATTERN.search(cap_text):
        score = min(score, _SEHR_STRENG_CAP)

    # Cap non-product types (books etc.): at most Sehr locker
    if _NON_PRODUCT_PATTERN.search(cap_text):
        score = min(score, _SEHR_LOCKER_CAP)

    # Cap pet products (cats/dogs/pets): at most Sehr locker
    if _PET_PRODUCT_PATTERN.search(text):
        score = min(score, _PET_PRODUCT_CAP)

    # Cap topical cosmetics (face/skin care): at most Sehr locker,
    # unless there is a clear oral supplement signal.
    if _TOPICAL_COSMETIC_PATTERN.search(cap_text):
        if not _ORAL_SUPPLEMENT_PATTERN.search(text):
            score = min(score, _TOPICAL_COSMETIC_CAP)

    return score


def is_relevant(name: str, category: str = "", threshold: int = 0) -> bool:
    """Check if a product is considered relevant.

    A product is relevant if its score is >= *threshold*.
    Default threshold=0 means: relevant unless clearly negative.
    """
    return score_product(name, category) >= threshold


# ── Manual relevance overrides ──────────────────────────────────────

MANUAL_RELEVANCE_SCORES: dict[str, int] = {
    "sehr_streng": 4,
    "streng": 3,
    "normal": 1,
    "locker": 0,
    "sehr_locker": -1,
    "irrelevant": -5,
}


def effective_score(product) -> int:
    """Return the effective relevance score for a product.

    Uses ``product.manual_relevance`` if set (maps to a fixed score),
    otherwise falls back to automatic keyword scoring (including description).
    """
    if product.manual_relevance:
        return MANUAL_RELEVANCE_SCORES.get(
            product.manual_relevance,
            score_product(product.name, product.category, 
                         (product.extra_data or {}).get("description", "")),
        )
    return score_product(product.name, product.category, 
                        (product.extra_data or {}).get("description", ""))


def relevance_label(name: str, category: str = "") -> str:
    """Return a human-readable relevance label.

    * ``"relevant"`` — positive score
    * ``"neutral"`` — score == 0
    * ``"irrelevant"`` — negative score
    """
    s = score_product(name, category)
    if s > 0:
        return "relevant"
    elif s < 0:
        return "irrelevant"
    return "neutral"
