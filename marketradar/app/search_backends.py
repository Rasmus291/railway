"""Custom DRF search backend with German umlaut normalisation.

Searches for "Nahrungsergänzungsmittel" also match
"Nahrungsergaenzungsmittel" and vice-versa.  Case is already handled
by DRF's default ``icontains`` lookup.
"""

from __future__ import annotations

import operator
from functools import reduce

from django.db.models import Q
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


# ── Custom search filter ────────────────────────────────────────────


class UmlautSearchFilter(SearchFilter):
    """Drop-in replacement for ``rest_framework.filters.SearchFilter``.

    For every search term the user enters, we also query for the
    umlaut and the ASCII variant so that *ä* matches *ae* and
    vice-versa.
    """

    def filter_queryset(self, request, queryset, view):
        search_fields = self.get_search_fields(view, request)
        search_terms = self.get_search_terms(request)

        if not search_fields or not search_terms:
            return queryset

        orm_lookups = [
            self.construct_search(str(field), queryset)
            for field in search_fields
        ]

        conditions = []
        for term in search_terms:
            # Build a set of unique search variants
            variants = {term, _umlauts_to_ascii(term), _ascii_to_umlauts(term)}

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
