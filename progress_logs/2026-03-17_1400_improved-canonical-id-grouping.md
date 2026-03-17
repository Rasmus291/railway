# Fix: canonical_id Gruppen-Logik (Size-Variant Matching)

## Problem

Produkte wie Zirkulin Vital in 3 verschiedenen Größen (200ml, 3x200ml,
6x200ml) bekamen jeweils eigene canonical_ids (P000002, P000007, P000024)
statt eine gemeinsame Gruppen-ID.

**Ursachen:**
1. `strip_quantity_from_name()` entfernte Mengenangaben (z.B. `6x200ml`),
   aber nicht Amazon-typische Beschreibungssuffixe wie `– 120 Tage Reichweite`
2. `find_size_variant()` hat `SIZE_VARIANT_NAME_MIN = 0.85` — mit langen,
   variierenden Beschreibungstexten im `base_name` waren die Ähnlichkeiten
   zu niedrig
3. Ohne Brand/Seller in der DB brach `find_size_variant()` vorzeitig ab
   (aber `_get_brand_name()` hatte bereits einen Name-Fallback → nicht das
   Hauptproblem)

## Änderungen

### `product_matcher.py`

**`strip_quantity_from_name()`** — jetzt auch Beschreibungs-Suffixe entfernen:
```python
# NEW: Truncate at first em-dash / pipe / " - " separator
# Many marketplace names follow "Product Name – Subtitle"
text = re.split(r"\s+[–—|]\s+|\s+-\s+|\s+\|\s+", text, maxsplit=1)[0]
```
Ergebnis: `"Zirkulin Vital Mikronährstoffkonzentrat (6x200ml) – 120 Tage…"`
→ `"zirkulin vital mikronährstoffkonzentrat"` (identisch für alle 3 Varianten)

**`SIZE_VARIANT_NAME_MIN`** erhöht: `0.85` → `0.93`
- Verhindert False Positives wie "ROTBÄCKCHEN Vital Eisen Formel" ≈ "Immun Formel" (0.90)
- Zirkulin-Varianten matchen trivially mit 1.0

**`find_size_variant()`** — brandloser Fallback:
- Wenn kein Brand erkannt → suche ohne Brand-Filter, aber mit höherem Threshold (0.95)
- Voraussetzung: `base_name` ≥ 4 Wörter (verhindert zu vage Matches)

### `management/commands/reassign_canonical_ids.py` (NEU)

Management Command das alle bestehenden Produkte durch die verbesserte
Size-Variant-Logik neu zuweist — retroaktiv ohne Re-Scrape:

```bash
python manage.py reassign_canonical_ids --dry-run  # Vorschau
python manage.py reassign_canonical_ids             # Ausführen
```

- Multi-Pass: Läuft bis keine Änderungen mehr passieren (Ketten-Matches)
- Circular-safe: Immer zur niedrigsten P-Nummer mergen
- Zirkulär-safe: `already_merged` Set verhindert doppelte Verarbeitung

## Ergebnis

```
Merge: 'Zirkulin Vital Mikronährstoffkonzentrat (6x200ml)' (P000024) → P000002
Merge: 'Zirkulin Vital Mikronährstoffkonzentrat (3x200ml)' (P000002) → P000002
Merge: 'hohes C Milder Multivitamin (6 x 1l)' (P000048) → P000025
Merge: 'hohes C Milder Multivitamin (1 x 1,5l)' (P000025) → P000025
```

Alle 3 Zirkulin-Varianten → P000002 ✅
Alle 3 hohes C-Varianten → P000025 ✅
