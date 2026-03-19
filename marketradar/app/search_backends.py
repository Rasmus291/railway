"""Custom DRF search backend with German umlaut normalisation.

Searches for "Nahrungsergänzungsmittel" also match
"Nahrungsergaenzungsmittel" and vice-versa.  Case is already handled
by DRF's default ``icontains`` lookup.
"""

from __future__ import annotations

import operator
from functools import reduce
from itertools import product as iter_product

from django.db.models import Q
from django.db.models.expressions import RawSQL
from rest_framework.filters import SearchFilter

# ── Umlaut ↔ ASCII mappings ─────────────────────────────────────────

_UMLAUT_TO_ASCII: list[tuple[str, str]] = [
    ("ä", "ae"),
    ("ö", "oe"),
    ("ü", "ue"),
    ("ß", "ss"),
]


def _umlauts_to_ascii(text: str) -> str:
    """Replace ä→ae, ö→oe, ü→ue, ß→ss (case-insensitive)."""
    for uml, asc in _UMLAUT_TO_ASCII:
        text = text.replace(uml, asc).replace(uml.upper(), asc.capitalize())
    return text


def _ascii_to_umlauts(text: str) -> str:
    """Replace ae→ä, oe→ö, ue→ü (case-insensitive).  Does NOT map ss→ß
    because too many false positives (e.g. 'Massage')."""
    for uml, asc in _UMLAUT_TO_ASCII[:3]:  # skip ß
        text = text.replace(asc, uml).replace(asc.capitalize(), uml.upper())
    return text


def generate_all_variants(text: str) -> list[str]:
    """Generate all 2^N umlaut/ASCII combinations for a search term.

    For each umlaut (or ASCII digraph) found, generates both the umlaut
    and ASCII form.  A word with N replaceable positions yields up to
    2^N unique variants.

    >>> sorted(generate_all_variants("Öl"))
    ['Oel', 'Öl']
    """
    choice_points: list[tuple[int, int, list[str]]] = []
    lower_text = text.lower()
    i = 0

    while i < len(text):
        found = False

        # Check for umlauts (single char → digraph)
        for uml, asc in _UMLAUT_TO_ASCII:
            if lower_text[i : i + len(uml)] == uml:
                orig = text[i : i + len(uml)]
                if text[i].isupper():
                    alt = asc.upper() if uml == "ß" else asc[0].upper() + asc[1:]
                else:
                    alt = asc
                choice_points.append((i, len(uml), [orig, alt]))
                i += len(uml)
                found = True
                break

        if found:
            continue

        # Check for ASCII digraphs (digraph → single char, skip ß/ss)
        for uml, asc in _UMLAUT_TO_ASCII[:3]:
            if lower_text[i : i + len(asc)] == asc:
                orig = text[i : i + len(asc)]
                alt = uml.upper() if text[i].isupper() else uml
                choice_points.append((i, len(asc), [orig, alt]))
                i += len(asc)
                found = True
                break

        if not found:
            i += 1

    if not choice_points:
        return [text]

    variants: set[str] = set()
    for combo in iter_product(*[cp[2] for cp in choice_points]):
        parts: list[str] = []
        prev_end = 0
        for idx, (start, length, _) in enumerate(choice_points):
            parts.append(text[prev_end:start])
            parts.append(combo[idx])
            prev_end = start + length
        parts.append(text[prev_end:])
        variants.add("".join(parts))

    return sorted(variants)


# ── Custom search filter ────────────────────────────────────────────


class UmlautSearchFilter(SearchFilter):
    """Drop-in replacement for ``rest_framework.filters.SearchFilter``.

    For every search term the user enters, we also query for all
    umlaut / ASCII combinations so that *ä* matches *ae* and
    vice-versa.

    Pass ``?search_exact=term`` to search for exactly one variant
    without umlaut expansion (used by the variant-chip UI).
    """

    def filter_queryset(self, request, queryset, view):
        search_fields = self.get_search_fields(view, request)

        # Check for exact (single-variant) search: filter by scrape source query
        exact_term = request.query_params.get("search_exact", "").strip()
        if exact_term:
            # Filter products whose extra_data.found_via_queries contains this variant
            from django.conf import settings
            engine = settings.DATABASES['default']['ENGINE']
            if 'postgresql' in engine:
                sql = (
                    "SELECT id FROM app_product WHERE "
                    "extra_data IS NOT NULL AND "
                    "EXISTS (SELECT 1 FROM jsonb_array_elements_text(extra_data->'found_via_queries') AS val WHERE val = %s)"
                )
            else:
                sql = (
                    "SELECT id FROM app_product WHERE EXISTS "
                    "(SELECT 1 FROM json_each(extra_data, '$.found_via_queries') WHERE value = %s)"
                )
            tagged = queryset.filter(pk__in=RawSQL(sql, [exact_term]))
            if tagged.exists():
                return tagged
            # Fallback: name-based icontains for products scraped before tagging
            search_terms = [exact_term]
            expand_variants = False
        else:
            search_terms = self.get_search_terms(request)
            expand_variants = True

        if not search_fields or not search_terms:
            return queryset

        orm_lookups = [
            self.construct_search(str(field), queryset)
            for field in search_fields
        ]

        conditions = []
        for term in search_terms:
            if expand_variants:
                # Build all 2^N umlaut/ASCII combinations
                variants = generate_all_variants(term)
            else:
                variants = [term]

            or_queries = [
                Q(**{lookup: variant})
                for variant in variants
                for lookup in orm_lookups
            ]
            # Each term must match via at least one variant + field
            conditions.append(reduce(operator.or_, or_queries))

        # All terms must be satisfied (AND across terms)
        queryset = queryset.filter(reduce(operator.and_, conditions))

        if self.must_call_distinct(queryset, search_fields):
            queryset = queryset.distinct()

        return queryset
