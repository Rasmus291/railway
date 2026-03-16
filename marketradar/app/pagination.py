"""Custom pagination classes for the MarketRadar API.

The default DRF PageNumberPagination does not support the ``page_size``
query parameter.  This subclass enables it so that API consumers can
request a custom page size, e.g. ``?page_size=25``, up to a configurable
maximum (1000).
"""

from rest_framework.pagination import PageNumberPagination


class FlexiblePageNumberPagination(PageNumberPagination):
    """PageNumberPagination that respects a ``page_size`` query parameter."""

    page_size_query_param = "page_size"
    max_page_size = 1000
