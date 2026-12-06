"""Geographic lookups shared by search, profiles and (later) matching.

Places only: nothing here decides legal authority. Division trees are shallow (≤ 3 levels in
the seeded data), so descendant lookups walk parent links level by level instead of loading a
whole country into memory.
"""

import unicodedata

from django.db.models import Q, QuerySet

from .models import AdministrativeDivision, City, Country

MAX_CITY_RESULTS = 20
MAX_DEPTH = 4


def fold(text: str) -> str:
    """Accent-folded, case-folded form used for `City.ascii_name` and search terms."""
    decomposed = unicodedata.normalize("NFKD", text or "")
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch)).casefold().strip()


def localized(obj, language: str) -> str:
    return (obj.translations or {}).get(language) or obj.name


def division_and_descendant_ids(division: AdministrativeDivision) -> list:
    ids = [division.id]
    frontier = [division.id]
    for _ in range(MAX_DEPTH):
        frontier = list(
            AdministrativeDivision.objects.filter(parent_id__in=frontier).values_list(
                "id", flat=True
            )
        )
        if not frontier:
            break
        ids.extend(frontier)
    return ids


def get_division(country: Country, value: str | None) -> AdministrativeDivision | None:
    """Accepts a division UUID or its country-scoped code ("TX", "69")."""
    if not value:
        return None
    lookup = Q(code__iexact=value)
    if len(value) == 36:
        lookup |= Q(id=value)
    return AdministrativeDivision.objects.filter(lookup, country=country, is_active=True).first()


def divisions_for(
    *, country: Country, level: str | None = None, parent: AdministrativeDivision | None = None
) -> QuerySet[AdministrativeDivision]:
    queryset = AdministrativeDivision.objects.filter(country=country, is_active=True)
    if level:
        queryset = queryset.filter(level=level.upper())
    if parent is not None:
        queryset = queryset.filter(id__in=division_and_descendant_ids(parent)).exclude(id=parent.id)
    return queryset.order_by("name")


def search_cities(
    *,
    country: Country,
    query: str = "",
    division: AdministrativeDivision | None = None,
    limit: int = MAX_CITY_RESULTS,
) -> QuerySet[City]:
    """Autocomplete: prefix matches first, then substring matches; never an unbounded list."""
    queryset = City.objects.filter(country=country, is_active=True).select_related("division")
    if division is not None:
        queryset = queryset.filter(division_id__in=division_and_descendant_ids(division))
    term = fold(query)[:64]
    if term:
        prefix = list(queryset.filter(ascii_name__startswith=term)[:limit])
        if len(prefix) < limit:
            seen = [city.id for city in prefix]
            prefix += list(
                queryset.filter(ascii_name__contains=term).exclude(id__in=seen)[
                    : limit - len(prefix)
                ]
            )
        return (
            City.objects.filter(id__in=[city.id for city in prefix])
            .select_related("division")
            .order_by("-population", "name")
        )
    return queryset[: max(1, min(limit, MAX_CITY_RESULTS))]


def city_path(city: City) -> list[AdministrativeDivision]:
    """Outermost-first divisions containing the city (e.g. [Auvergne-Rhône-Alpes, Rhône])."""
    path = []
    node = city.division
    for _ in range(MAX_DEPTH):
        if node is None:
            break
        path.append(node)
        node = node.parent
    return list(reversed(path))


def division_ancestor_ids(division: AdministrativeDivision | None) -> list:
    """The division and every division containing it (department → region)."""
    ids = []
    node = division
    for _ in range(MAX_DEPTH):
        if node is None:
            break
        ids.append(node.id)
        node = node.parent
    return ids
