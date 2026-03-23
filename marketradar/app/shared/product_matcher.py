"""Cross-platform product matching via canonical IDs.

PURPOSE:
    The same physical product (e.g. "LaVita Vitalstoffkonzentrat 500ml") may
    appear on multiple platforms (Amazon, eBay, shop websites) under different
    names and external IDs.  This module assigns a shared `canonical_id` so
    that all listings of the same product can be linked together.

HOW IT WORKS:
    When a product is scraped, it is compared against all existing products
    from OTHER platforms.  A weighted score is computed from multiple signals
    (name similarity, brand, price, quantity, category).  If the score exceeds
    a threshold, the products are considered identical and share a canonical_id.

MATCHING SIGNALS (configurable weights — see MATCH_WEIGHTS dict):
    1. Name similarity  (40%) — fuzzy string comparison of product names
    2. Brand match       (25%) — exact match of normalised brand/seller names
    3. Price proximity   (15%) — price within ±15% tolerance
    4. Quantity match    (15%) — extracted fill size / piece count from name
    5. Category match     (5%) — same detected product category

THRESHOLDS (see SCORE_THRESHOLDS dict):
    - AUTO_MATCH  ≥ 0.75 → automatically link as same product
    - LIKELY      ≥ 0.50 → could be reviewed manually (future feature)
    - below 0.50         → considered different products

TUNING:
    To adjust the matching behaviour, modify the dictionaries below:
    - MATCH_WEIGHTS   — change how much each signal contributes
    - SCORE_THRESHOLDS — adjust when automatic linking happens
    - PRICE_TOLERANCE  — how much prices can differ (±%)
    - NAME_SIMILARITY_MIN — minimum name similarity to count as positive signal
"""

from __future__ import annotations

import re
from difflib import SequenceMatcher

# ═══════════════════════════════════════════════════════════════════════
# BRAND NORMALIZATION — strip marketplace-specific noise from brands
# ═══════════════════════════════════════════════════════════════════════

_BRAND_PREFIXES = [
    "besuche den ", "besuche die ", "besuche das ",
    "shop apotheke - ", "ebay - ", "amazon - ",
    "shop otto - ", "otto - ", "rewe - ",
]

_BRAND_SUFFIXES = [
    "-store", "-verlag", "-shop", "-de",
    " store", " shop", " verlag",
    "_store", "_shop", "_verlag", "_de",
]


def normalize_brand(name: str) -> str:
    """Strip marketplace-specific prefixes/suffixes from a brand name.

    Examples:
        "Besuche den NURALIA-Store"        → "NURALIA"
        "SHOP APOTHEKE - Kloster Kitchen"  → "Kloster Kitchen"
        "kopp-verlag"                      → "kopp"
        "eBay - atrevete-store"            → "atrevete"
        "Kloster Kitchen"                  → "Kloster Kitchen"  (unchanged)
    """
    s = name.strip()
    if not s:
        return ""
    low = s.lower()
    for prefix in _BRAND_PREFIXES:
        if low.startswith(prefix):
            s = s[len(prefix):]
            low = s.lower()
    for suffix in _BRAND_SUFFIXES:
        if low.endswith(suffix):
            s = s[:len(s) - len(suffix)]
            low = s.lower()
    # Clean up residual hyphens/underscores at edges
    s = s.strip("-_ ")
    return s


# ═══════════════════════════════════════════════════════════════════════
# CONFIGURATION — edit these to tune the matching behaviour
# ═══════════════════════════════════════════════════════════════════════

# How much each signal contributes to the overall score (must sum to 1.0).
MATCH_WEIGHTS = {
    "name":     0.40,   # Product name fuzzy similarity
    "brand":    0.25,   # Brand / seller name match
    "price":    0.15,   # Price proximity
    "quantity": 0.15,   # Extracted quantity (ml, g, Stück, etc.)
    "category": 0.05,   # Product form category (Kapseln, Pulver, etc.)
}

# Score thresholds for linking decisions.
SCORE_THRESHOLDS = {
    "auto_match": 0.75,   # ≥ this → automatically assign same canonical_id
    "likely":     0.50,   # ≥ this → flag as probable match (future use)
}

# Price tolerance: products with prices within ±15% are considered similar.
PRICE_TOLERANCE = 0.15

# Minimum name similarity (0–1) to get a positive name score contribution.
# Below this, the name signal contributes 0.
NAME_SIMILARITY_MIN = 0.50


# ═══════════════════════════════════════════════════════════════════════
# QUANTITY EXTRACTION
# ═══════════════════════════════════════════════════════════════════════

# Regex to find quantities like "500ml", "100 Kapseln", "1.5kg", "250 g"
# Groups: (number, unit)
_QUANTITY_RE = re.compile(
    r"(\d+(?:[.,]\d+)?)\s*"
    r"(ml|l|liter|cl|g|kg|mg|"
    r"stück|stk|stk\.|st\.|"
    r"kapseln|tabletten|tabs|"
    r"capsules|tablets|caps|"
    r"sachets?|beutel|portionen|"
    r"ampullen|flaschen)",
    re.IGNORECASE,
)

# Normalise units to a standard form for comparison.
_UNIT_MAP = {
    # volume
    "ml": "ml", "cl": "ml", "l": "ml", "liter": "ml",
    # weight
    "mg": "mg", "g": "g", "kg": "g",
    # pieces
    "stück": "pcs", "stk": "pcs", "stk.": "pcs", "st.": "pcs",
    "kapseln": "pcs", "tabletten": "pcs", "tabs": "pcs",
    "capsules": "pcs", "tablets": "pcs", "caps": "pcs",
    "sachet": "pcs", "sachets": "pcs", "beutel": "pcs",
    "portionen": "pcs", "ampullen": "pcs", "flaschen": "pcs",
}

# Multipliers to convert all units within a group to the base unit.
_UNIT_MULTIPLIER = {
    # volume → ml
    "cl": 10, "l": 1000, "liter": 1000,
    # weight → base (mg stays mg, g stays g, kg → g)
    "kg": 1000,
}

# ═══════════════════════════════════════════════════════════════════════
# SIZE-VARIANT GROUPING
# Products from the same brand sold in different sizes/quantities
# (e.g. "Vital Ultra 500ml" vs "Vital Ultra 2x500ml") share one
# canonical_id.
# ═══════════════════════════════════════════════════════════════════════

# Multiplier-quantity combos: "2x500ml", "3 x 250 g", etc.
_MULTI_QUANTITY_RE = re.compile(
    r"\b\d+\s*x\s*\d+(?:[.,]\d+)?\s*"
    r"(?:ml|l|liter|cl|g|kg|mg|"
    r"stück|stk|stk\.|st\.|"
    r"kapseln|tabletten|tabs|"
    r"capsules|tablets|caps|"
    r"sachets?|beutel|portionen|"
    r"ampullen|flaschen)\b",
    re.IGNORECASE,
)

# Pack descriptors: "2er Pack", "Doppelpack", "Vorratspackung", etc.
_PACK_RE = re.compile(
    r"\b\d+\s*(?:er)?\s*(?:pack|set|stück)\b|"
    r"\b(?:doppelpack|dreierpack|vorratspackung|großpackung|sparpack|vorteilspack|multipack)\b",
    re.IGNORECASE,
)

# Minimum base-name similarity for size-variant grouping.
# 0.93 ensures only genuinely identical base names match — prevents
# "Product Eisen Formel" from matching "Product Immun Formel" (0.90).
SIZE_VARIANT_NAME_MIN = 0.93


def strip_quantity_from_name(name: str) -> str:
    """Remove quantity/size info from a product name to get the base identity.

    Examples:
        "Vital Ultra 500ml"                         → "vital ultra"
        "Vital Ultra 2x500ml"                       → "vital ultra"
        "Vitamin D3 120 Kapseln"                    → "vitamin d3"
        "LaVita 500ml Doppelpack"                   → "lavita"
        "Zirkulin Vital (6x200ml) – 120 Tage Rei…" → "zirkulin vital"
    """
    text = name.strip()
    # Remove multiplier-quantity combos first (e.g. "2x500ml")
    text = _MULTI_QUANTITY_RE.sub("", text)
    # Remove simple quantities (e.g. "500ml", "120 Kapseln")
    text = _QUANTITY_RE.sub("", text)
    # Remove pack descriptors
    text = _PACK_RE.sub("", text)
    # Truncate at first em-dash / pipe / double-hyphen separator.
    # Many marketplace names follow "Product Name – Subtitle / Tagline";
    # the subtitle is irrelevant for identity matching.
    text = re.split(r"\s+[–—|]\s+|\s+-\s+|\s+\|\s+", text, maxsplit=1)[0]
    # Clean up residual separators and whitespace
    text = re.sub(r"\s*[-|,()]+\s*$", "", text)
    text = re.sub(r"^\s*[-|,()\s]+", "", text)
    text = re.sub(r"\s+", " ", text).strip().lower()
    return text


def _extract_unit_group(name: str) -> str | None:
    """Extract the base unit group from a product name.

    Returns "ml", "g", "mg", or "pcs" — or None if no unit found.
    Products must share the same unit group to be considered size variants.
    """
    qty = extract_quantity(name)
    if qty is None:
        return None
    return qty[1]  # base_unit after normalisation


def find_size_variant(product):
    """Find an existing product that is a size variant of the given product.

    Looks for products with the same brand, matching base name (after
    stripping quantity/size info), AND the same product form (unit group).
    This prevents grouping "Product 60 Kapseln" with "Product 500ml"
    since those are different products (pcs ≠ ml).

    Searches across ALL platforms.  Returns the first match, or None.

    Brand matching strategy (in order):
      1. Exact brand FK or seller_name match
      2. Brand name appears in product.name (icontains)
      3. Brandless fallback: if base_name ≥ 4 words, search without brand
         filter but apply a higher name-similarity threshold (0.92).
    """
    from marketradar.app.models import Product

    brand_name = _get_brand_name(product)

    base_name = strip_quantity_from_name(product.name)
    if not base_name:
        return None

    product_unit = _extract_unit_group(product.name)
    # If we can't determine the unit, skip variant grouping entirely
    # to avoid false positives.
    if product_unit is None:
        return None

    from django.db.models import Q

    if brand_name:
        norm_brand = normalize_brand(brand_name)
        filter_q = (
            Q(brand__name__icontains=norm_brand)
            | Q(seller_name__icontains=norm_brand)
        )
        # Fallback: also search by normalized brand name in product name.
        if len(norm_brand) >= 3:
            filter_q |= Q(name__icontains=norm_brand)

        candidates = (
            Product.objects
            .exclude(id=product.id)
            .filter(filter_q)
            .exclude(canonical_id="")
            .select_related("brand")[:200]
        )
        name_threshold = SIZE_VARIANT_NAME_MIN
    else:
        # No brand known – only proceed if base_name is specific enough.
        # ≥ 4 words → threshold 0.95 (e.g. "rotbäckchen vital eisen plus")
        # ≥ 2 words → threshold 0.98 (near-exact, e.g. "vital ultra")
        #   The unit-group check below still guards against cross-type matches.
        word_count = len(base_name.split())
        if word_count < 2:
            return None
        candidates = (
            Product.objects
            .exclude(id=product.id)
            .exclude(canonical_id="")
            .select_related("brand")[:500]
        )
        # Use higher threshold when there is no brand to anchor the match.
        name_threshold = 0.95 if word_count >= 4 else 0.98

    for candidate in candidates:
        # Must have the same product form (unit group)
        candidate_unit = _extract_unit_group(candidate.name)
        if candidate_unit != product_unit:
            continue

        candidate_base = strip_quantity_from_name(candidate.name)
        if not candidate_base:
            continue
        ratio = SequenceMatcher(None, base_name, candidate_base).ratio()
        if ratio >= name_threshold:
            return candidate

    return None


def extract_quantity(name: str) -> tuple[float, str] | None:
    """Extract the first quantity (amount + normalised unit) from a product name.

    Examples:
        "LaVita 500ml"           → (500.0, "ml")
        "Vitamin D3 120 Kapseln" → (120.0, "pcs")
        "Protein Pulver 1.5 kg"  → (1500.0, "g")
        "No quantity here"       → None

    Returns:
        (normalised_amount, base_unit) or None if no quantity found.
    """
    match = _QUANTITY_RE.search(name)
    if not match:
        return None

    raw_amount = float(match.group(1).replace(",", "."))
    raw_unit = match.group(2).lower()

    base_unit = _UNIT_MAP.get(raw_unit, raw_unit)
    multiplier = _UNIT_MULTIPLIER.get(raw_unit, 1)
    normalised_amount = raw_amount * multiplier

    return (normalised_amount, base_unit)


# ═══════════════════════════════════════════════════════════════════════
# INDIVIDUAL SIGNAL SCORERS
# Each returns a float 0.0–1.0 representing how similar two products
# are for that particular signal.
# ═══════════════════════════════════════════════════════════════════════

def _score_name(name_a: str, name_b: str) -> float:
    """Fuzzy name similarity using SequenceMatcher and distinctive word overlap.

    Returns 1.0 for identical names, 0.0 if below NAME_SIMILARITY_MIN.
    Names are lowercased and stripped before comparison.

    Also uses:
    - Core name comparison (stripped of quantities)
    - Truncated comparison (first 6 words) to avoid penalty from long titles
    - Distinctive word overlap (brand/product-specific words)
    """
    a = name_a.strip().lower()
    b = name_b.strip().lower()

    if not a or not b:
        return 0.0

    ratio = SequenceMatcher(None, a, b).ratio()

    # Core name comparison (stripped of quantities)
    core_a = strip_quantity_from_name(name_a)
    core_b = strip_quantity_from_name(name_b)
    if core_a and core_b:
        core_ratio = SequenceMatcher(None, core_a, core_b).ratio()
        ratio = max(ratio, core_ratio)

        # Truncated comparison: first ~6 words of each core name
        trunc_a = " ".join(core_a.split()[:6])
        trunc_b = " ".join(core_b.split()[:6])
        trunc_ratio = SequenceMatcher(None, trunc_a, trunc_b).ratio()
        ratio = max(ratio, trunc_ratio)

    # Distinctive word overlap: how many brand/unique words do they share?
    from marketradar.app.shared.word_classifier import distinctive_word_overlap
    dw_overlap = distinctive_word_overlap(name_a, name_b)
    # Boost only when base names are already highly similar (≥ 0.93).
    # This prevents brand-only overlaps from inflating the score for
    # different-formula products, e.g. "Rotbäckchen Immun Formel" ≠
    # "Rotbäckchen Vitaminformel" share only the brand as distinctive word.
    if dw_overlap > 0:
        if core_a and core_b:
            core_sim = SequenceMatcher(None, core_a, core_b).ratio()
            if core_sim >= 0.93:  # base names nearly identical → allow boost
                ratio = max(ratio, dw_overlap)
            # else: dw_overlap in brand-only territory, do NOT boost
        else:
            ratio = max(ratio, dw_overlap)  # no core names available → allow boost

    if ratio < NAME_SIMILARITY_MIN:
        return 0.0

    return ratio


def _score_brand(brand_a: str, brand_b: str) -> float:
    """Brand / seller name match with normalization and fuzzy token overlap.

    Returns 1.0 for exact match (case-insensitive), 0.0 otherwise.
    Both empty brands also return 0.0 (no signal, not a confirmation).

    Brands are normalized first to strip marketplace noise:
        "Besuche den NURALIA-Store" → "NURALIA"
        "kopp-verlag"              → "kopp"
    """
    a = normalize_brand(brand_a).lower()
    b = normalize_brand(brand_b).lower()

    if not a or not b:
        return 0.0  # missing brand = no signal

    if a == b:
        return 1.0

    # Partial match: one brand contained in the other
    # (e.g. "Rabenhorst" in "Haus Rabenhorst O. Lauffs GmbH")
    if a in b or b in a:
        return 0.8

    # Token-based overlap: at least one significant shared word (≥ 3 chars)
    # Handles "Kloster Kitchen" vs "Kitchen Kloster" or similar reorderings.
    tokens_a = set(a.split())
    tokens_b = set(b.split())
    shared = tokens_a & tokens_b
    if shared and any(len(t) >= 3 for t in shared):
        return 0.7

    return 0.0


def _score_price(price_a: float | None, price_b: float | None) -> float:
    """Price proximity score.

    Returns 1.0 if prices are identical, decays linearly to 0.0 at
    PRICE_TOLERANCE distance.  Returns 0.0 if either price is missing.

    Example with PRICE_TOLERANCE = 0.15:
        €50 vs €50 → 1.0
        €50 vs €55 → 0.33 (10% apart, scored as 1 - 0.10/0.15)
        €50 vs €58 → 0.0  (16% apart, beyond tolerance)
    """
    if price_a is None or price_b is None:
        return 0.0
    if price_a <= 0 or price_b <= 0:
        return 0.0

    # Relative difference based on the average of both prices.
    avg = (price_a + price_b) / 2
    diff = abs(price_a - price_b) / avg

    if diff > PRICE_TOLERANCE:
        return 0.0

    # Linear interpolation: 0% diff → 1.0, PRICE_TOLERANCE diff → 0.0
    return 1.0 - (diff / PRICE_TOLERANCE)


def _score_quantity(name_a: str, name_b: str) -> float:
    """Quantity match based on extracted amounts from product names.

    Returns 1.0 if both products have the same quantity in the same unit.
    Returns 0.0 if quantities differ, units differ, or no quantity found.
    """
    qty_a = extract_quantity(name_a)
    qty_b = extract_quantity(name_b)

    if qty_a is None or qty_b is None:
        return 0.0  # can't compare → no signal

    amount_a, unit_a = qty_a
    amount_b, unit_b = qty_b

    # Different unit groups → definitely different products
    if unit_a != unit_b:
        return 0.0

    # Exact amount match
    if amount_a == amount_b:
        return 1.0

    # Allow small tolerance (±5%) for rounding differences
    if amount_a > 0:
        diff = abs(amount_a - amount_b) / amount_a
        if diff <= 0.05:
            return 0.9

    return 0.0


def _score_category(category_a: str, category_b: str) -> float:
    """Category match.

    Returns 1.0 if categories are identical, 0.0 otherwise.
    Empty categories return 0.0 (no signal).
    """
    a = category_a.strip().lower()
    b = category_b.strip().lower()

    if not a or not b:
        return 0.0

    return 1.0 if a == b else 0.0


# ═══════════════════════════════════════════════════════════════════════
# COMPOSITE MATCHING
# ═══════════════════════════════════════════════════════════════════════

def compute_match_score(product_a, product_b) -> float:
    """Compute a weighted similarity score (0.0–1.0) between two products.

    Each product can be a Django Product model instance or any object with
    attributes: name, brand (or brand.name), seller_name, price, category.

    The score is a weighted sum of individual signal scores, using the
    weights defined in MATCH_WEIGHTS.
    """
    # Extract brand name from different possible shapes
    brand_a = _get_brand_name(product_a)
    brand_b = _get_brand_name(product_b)

    price_a = float(product_a.price) if product_a.price is not None else None
    price_b = float(product_b.price) if product_b.price is not None else None

    # Brand score: also check if one brand appears in the other's product name
    brand_score = _score_brand(brand_a, brand_b)
    if brand_score == 0.0:
        name_a_lower = (product_a.name or "").lower()
        name_b_lower = (product_b.name or "").lower()
        norm_a = normalize_brand(brand_a).lower()
        norm_b = normalize_brand(brand_b).lower()
        if norm_a and len(norm_a) >= 3 and norm_a in name_b_lower:
            brand_score = 0.7
        elif norm_b and len(norm_b) >= 3 and norm_b in name_a_lower:
            brand_score = 0.7

    scores = {
        "name":     _score_name(product_a.name, product_b.name),
        "brand":    brand_score,
        "price":    _score_price(price_a, price_b),
        "quantity": _score_quantity(product_a.name, product_b.name),
        "category": _score_category(product_a.category or "", product_b.category or ""),
    }

    # Weighted sum
    total = sum(scores[k] * MATCH_WEIGHTS[k] for k in MATCH_WEIGHTS)
    return round(total, 4)


def _get_brand_name(product) -> str:
    """Extract a brand name string from a product, normalized.

    Handles both Django ORM objects (product.brand.name) and plain
    objects (product.brand as string).  Falls back to seller_name,
    then tries to extract the brand from the beginning of the product name.

    The result is passed through normalize_brand() to strip marketplace
    noise like "Besuche den …-Store" or "kopp-verlag".
    """
    raw = ""

    # Try brand.name (Django FK)
    brand = getattr(product, "brand", None)
    if brand is not None:
        if hasattr(brand, "name"):
            if brand.name:
                raw = brand.name
        elif isinstance(brand, str) and brand:
            raw = brand

    # Fallback: seller_name
    if not raw:
        seller = getattr(product, "seller_name", "") or ""
        if seller:
            raw = seller

    # Last resort: extract brand from the beginning of the product name.
    if not raw:
        raw = _extract_brand_from_name(getattr(product, "name", "") or "")

    return normalize_brand(raw)


# Regex to split product name at typical brand/product boundaries
_BRAND_SPLIT_RE = re.compile(
    r"\s+[-–—|:]\s+|"   # " - ", " – ", " | ", ": "
    r"\s*[,(]\s*"        # ", " or " ("
)


def _extract_brand_from_name(name: str) -> str:
    """Try to extract the brand from the beginning of a product name.

    Uses the word_classifier to identify distinctive (brand-like) words
    at the beginning of the product name.

    Examples:
        "hohes C Multivitamin (12 x 0,5)"   → "hohes C"
        "RABENHORST Wohlfühlen mit Eisen"    → "RABENHORST"
        "Pfanner Multivitaminsaft 8 x 1l"    → "Pfanner"
        "Dr. Wolz Vitalkomplex 500ml"        → "Dr. Wolz"
        "Sanostol Multi-Vitamine: Für Kinder"→ "Sanostol"
    """
    if not name:
        return ""

    from marketradar.app.shared.word_classifier import is_distinctive_word

    # Split at typical separators
    parts = _BRAND_SPLIT_RE.split(name, maxsplit=1)
    if not parts:
        return ""

    prefix = parts[0].strip()
    words = prefix.split()
    if not words:
        return ""

    # Collect leading distinctive words (stop at first common word)
    # Limit to max 2 brand words (most brands are 1-2 words, e.g. "Dr. Wolz")
    MAX_BRAND_WORDS = 2
    brand_words = []
    for word in words:
        clean = re.sub(r"[®™©]+$", "", word)
        if is_distinctive_word(clean):
            brand_words.append(word)
            if len(brand_words) >= MAX_BRAND_WORDS:
                break
        elif brand_words:
            # Second chance: "Dr." prefix or short linking word (doesn't count toward limit)
            if clean.endswith(".") or len(clean) <= 2:
                brand_words.append(word)
                continue
            break
        else:
            # First word is common → check special case "hohes C"
            if len(words) >= 2 and len(words[1]) <= 2 and words[1][0].isupper():
                return " ".join(words[:2])
            break

    if brand_words:
        return " ".join(brand_words)
    return ""


# ═══════════════════════════════════════════════════════════════════════
# CANONICAL ID ASSIGNMENT
# ═══════════════════════════════════════════════════════════════════════

def find_best_match(product, candidates) -> tuple | None:
    """Find the best matching candidate for a product.

    Args:
        product:    The product to match against.
        candidates: Iterable of products from OTHER platforms.

    Returns:
        (best_candidate, score) if score ≥ auto_match threshold AND
        both names are sufficiently similar, else None.
    """
    best_score = 0.0
    best_candidate = None

    for candidate in candidates:
        score = compute_match_score(product, candidate)
        if score > best_score:
            # Safety: require positive name similarity (not just brand/price match)
            name_sim = _score_name(product.name, candidate.name)
            if name_sim > 0:
                best_score = score
                best_candidate = candidate

    if best_score >= SCORE_THRESHOLDS["auto_match"]:
        return (best_candidate, best_score)

    return None


def _next_p_id() -> str:
    """Generate the next sequential P-format canonical ID (P000001, P000002, …)."""
    from marketradar.app.models import Product

    last_seq = (
        Product.objects
        .filter(canonical_id__regex=r"^P\d+$")
        .order_by("-canonical_id")
        .values_list("canonical_id", flat=True)
        .first()
    )
    if last_seq:
        try:
            next_id = int(last_seq[1:]) + 1
        except (ValueError, IndexError):
            next_id = 1
    else:
        next_id = 1
    return f"P{next_id:06d}"


def assign_canonical_id(product) -> str:
    """Assign a canonical_id to a product by matching against other platforms.

    Logic:
        0. **Size-variant check** — if another product from the same brand has
           the same base name (after stripping quantity/size info), reuse its
           canonical_id.  E.g. "Vital Ultra 500ml" and "Vital Ultra 2x500ml"
           will share the same ID.
        1. Look for products on OTHER platforms that might be the same product.
        2. Pre-filter candidates by brand/category to keep it fast.
        3. Score each candidate.
        4. If a match is found (score ≥ threshold) → reuse its canonical_id.
        5. No match → generate a new P-format ID (P000001, P000002, …).
        6. Save the canonical_id to the product.

    Always attempts cross-platform matching, even if the product already has
    a canonical_id from the pre_save signal.  If a cross-platform match is
    found, the matched product's canonical_id takes precedence.

    Returns:
        The assigned canonical_id (existing or newly matched).
    """
    from marketradar.app.models import Product

    # ── Step 0: Size-variant grouping (same product, different size) ──
    size_match = find_size_variant(product)
    if size_match and size_match.canonical_id:
        canonical_id = size_match.canonical_id
        if product.canonical_id != canonical_id:
            product.canonical_id = canonical_id
            product.save(update_fields=["canonical_id"])
        return canonical_id

    # ── Build candidate pool: products from OTHER platforms ───────────
    # Include ALL products from other platforms (including those without
    # a canonical_id yet) so that unlinked products can be matched and
    # both assigned a shared ID.
    candidates = Product.objects.exclude(
        platform=product.platform  # only other platforms
    ).exclude(
        id=product.id  # exclude self
    ).select_related("brand")

    # Pre-filter by brand if available.
    # Use icontains (not iexact) to handle partial brand matches like
    # "KOPP" in "Kopp Verlag", and also search for the normalized brand
    # inside product names (covers products where brand FK is unset).
    brand_name = _get_brand_name(product)
    if brand_name and len(brand_name) >= 3:
        from django.db.models import Q
        candidates = candidates.filter(
            Q(brand__name__icontains=brand_name) |
            Q(seller_name__icontains=brand_name) |
            Q(name__icontains=brand_name) |       # brand in product name
            Q(seller_name="") |                    # include brandless products
            Q(brand__isnull=True)                  # include products without brand FK
        )

    # Pre-filter by category if available.
    # "Sonstiges" is a catch-all category that should not restrict matching.
    if product.category and product.category != "Sonstiges":
        from django.db.models import Q as Q2
        candidates = candidates.filter(
            Q2(category=product.category) | Q2(category="") | Q2(category="Sonstiges")
        )

    # ── Score candidates ─────────────────────────────────────────────
    result = find_best_match(product, candidates[:500])  # cap for safety

    if result:
        matched_product, score = result
        # Reuse the matched product's canonical_id (P-format).
        if matched_product.canonical_id:
            canonical_id = matched_product.canonical_id
        else:
            canonical_id = _next_p_id()
            matched_product.canonical_id = canonical_id
            matched_product.save(update_fields=["canonical_id"])
    else:
        # No match → keep existing P-format ID (from signal), or generate new one.
        if product.canonical_id and re.match(r"^P\d{6}$", product.canonical_id):
            return product.canonical_id  # already has valid P-format from signal
        canonical_id = _next_p_id()

    # Only save if canonical_id actually changed
    if product.canonical_id != canonical_id:
        product.canonical_id = canonical_id
        product.save(update_fields=["canonical_id"])

    return canonical_id
