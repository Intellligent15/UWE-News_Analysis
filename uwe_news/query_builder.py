from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from typing import List, Optional

import yaml

from uwe_news.geo_lookup import FipsCityLookup


# ----------------- Data structures ----------------- #

@dataclass
class Location:
    """
    Represents a geographic area derived from a FIPS code.

    This is the canonical geo object used by the query builder.
    """
    fips: str
    county_name: str
    state_name: str
    state_abbrev: Optional[str]  # can be None if not present in CSV
    cities: List[str]

    @property
    def display_name(self) -> str:
        """Human-friendly label like 'Dallas County, Texas'."""
        return f"{self.county_name}, {self.state_name}"


@dataclass
class NewsSearchRequest:
    """
    Represents a fully formed search request for the News API layer.
    """
    query: str
    from_date: date
    to_date: date
    location: Location
    wood_terms_used: List[str]
    location_terms_used: List[str]


# ----------------- Keyword loading ----------------- #

def load_wood_keywords(config_path: str) -> List[str]:
    """
    Load wood-related keyword phrases from a YAML config file.

    Expected structure:
        wood_keywords:
          - "wood reuse"
          - "wood recycling"
          - ...

    Returns:
        List of keyword phrases (as plain strings, not yet quoted).
    """
    with open(config_path, "r", encoding="utf-8") as f:
        config = yaml.safe_load(f) or {}
    keywords = config.get("wood_keywords", [])
    # Ensure all are strings and strip whitespace
    return [str(k).strip() for k in keywords if str(k).strip()]


# ----------------- Location building ----------------- #

def build_location_from_fips(fips: str, lookup: FipsCityLookup) -> Location:
    """
    Given a FIPS code and a FipsCityLookup, build a normalized Location.

    Assumes:
      - FIPtoCities(fips) returns a list of dicts with keys:
          "city", "state", "fips"
      - All rows for a given FIPS share the same county + state.
    """
    fips = str(fips).strip()
    rows = lookup.FIPtoCities(fips)
    if not rows:
        raise ValueError(f"No cities found for FIPS '{fips}'.")

    # Derive county name & state name from the first row.
    # If your CSV contains county names separately, you can adapt this.
    # For now we assume "state" is the full state name and county name
    # is implied by the FIPS (or could be added later).
    state_name = rows[0]["state"]
    # You may want a separate county_name column; for now use "FIPS {fips}" as a fallback.
    county_name = f"FIPS {fips}"

    cities = sorted({row["city"] for row in rows if row["city"]})

    # If you have state abbreviations in your CSV, you can pull them here.
    # For now we leave state_abbrev as None.
    state_abbrev = None

    return Location(
        fips=fips,
        county_name=county_name,
        state_name=state_name,
        state_abbrev=state_abbrev,
        cities=cities,
    )


def build_location_from_city(
    city_name: str,
    lookup: FipsCityLookup,
    strategy: str = "first",
) -> Location:
    """
    Build a Location starting from a city/town name.

    This is NON-INTERACTIVE; it is intended for backend usage.
    It uses CitytoFIPOptions and picks a FIPS based on `strategy`.

    Args:
        city_name: User-provided city name (e.g., "Dallas").
        lookup: FipsCityLookup instance.
        strategy:
            - "first": pick the first match returned by CitytoFIPOptions.
                      (OK as a default; a UI can show options instead.)
            - Later you could support other strategies (e.g., prefer a certain state).

    Returns:
        Location object for the chosen FIPS.

    Raises:
        ValueError if no matches are found.
    """
    options = lookup.CitytoFIPOptions(city_name)
    if not options:
        raise ValueError(f"No matches found for city '{city_name}'.")

    # For now, simple strategy: choose the first option.
    chosen = options[0]
    chosen_fips = chosen["fips"]

    return build_location_from_fips(chosen_fips, lookup)


# ----------------- Location term generation ----------------- #

def _quote(term: str) -> str:
    """
    Wrap a term in double quotes, escaping internal quotes if any.
    """
    term = term.strip()
    term = term.replace('"', r"\"")
    return f"\"{term}\""


def build_location_terms(
    location: Location,
    max_cities: int = 10,
) -> List[str]:
    """
    Given a Location, build a list of location-related phrases
    to use in the NewsAPI 'q' parameter.

    Strategy:
      - County-level terms where possible.
      - City-level terms as "City, State" (and optionally others).
      - Limit the number of cities to avoid overly long queries.

    Args:
        location: Location object.
        max_cities: Maximum number of city terms to include.

    Returns:
        List of quoted phrases (strings).
    """
    terms: List[str] = []

    # County-level terms (if we know something better than "FIPS xxx")
    if not location.county_name.startswith("FIPS "):
        # e.g. "Dallas County, Texas"
        county_phrase = f"{location.county_name}, {location.state_name}"
        terms.append(_quote(county_phrase))

    # City-level terms as "City, State"
    cities = location.cities[:max_cities]
    for city in cities:
        city_state = f"{city}, {location.state_name}"
        terms.append(_quote(city_state))

        # If you later add state abbreviations, you could also add "City, TX" variants here.

    # Deduplicate terms while preserving order
    seen = set()
    deduped_terms = []
    for t in terms:
        if t not in seen:
            seen.add(t)
            deduped_terms.append(t)

    return deduped_terms


def build_wood_terms(wood_keywords: List[str]) -> List[str]:
    """
    Convert plain wood-related keyword phrases into quoted terms
    for the query.

    Args:
        wood_keywords: List of phrases, e.g. ["wood reuse", "reclaimed wood"]

    Returns:
        List of quoted terms, e.g. ['"wood reuse"', '"reclaimed wood"']
    """
    return [_quote(k) for k in wood_keywords if k.strip()]


# ----------------- Query combination ----------------- #

def combine_terms_for_newsapi(
    location_terms: List[str],
    wood_terms: List[str],
) -> str:
    """
    Combine location terms and wood terms into a single NewsAPI 'q' string.

    Form:
        (location1 OR location2 OR ...)
        AND
        (wood1 OR wood2 OR ...)

    Args:
        location_terms: List of quoted location phrases.
        wood_terms: List of quoted wood-related phrases.

    Returns:
        A boolean query string for the NewsAPI 'q' parameter.
    """
    if not location_terms:
        raise ValueError("No location terms provided for query.")
    if not wood_terms:
        raise ValueError("No wood-related terms provided for query.")

    location_part = "(" + " OR ".join(location_terms) + ")"
    wood_part = "(" + " OR ".join(wood_terms) + ")"

    return f"{location_part} AND {wood_part}"


# ----------------- Request builder (public entry points) ----------------- #

def build_search_request_for_fips(
    fips: str,
    lookup: FipsCityLookup,
    wood_keywords_config_path: str,
    years: int = 3,
    max_cities: int = 10,
) -> NewsSearchRequest:
    """
    High-level helper to build a NewsSearchRequest for a given FIPS.

    Steps:
      1. Build Location from FIPS.
      2. Load wood keywords from config.
      3. Build location terms and wood terms.
      4. Combine into a NewsAPI query string.
      5. Compute from/to dates based on 'years'.

    Returns:
      NewsSearchRequest object, ready to be passed into NewsApiOrgClient.search().
    """
    location = build_location_from_fips(fips, lookup)
    wood_keywords = load_wood_keywords(wood_keywords_config_path)
    location_terms = build_location_terms(location, max_cities=max_cities)
    wood_terms = build_wood_terms(wood_keywords)

    query = combine_terms_for_newsapi(location_terms, wood_terms)

    today = date.today()
    from_date = date(today.year - years, today.month, today.day)
    to_date = today

    return NewsSearchRequest(
        query=query,
        from_date=from_date,
        to_date=to_date,
        location=location,
        wood_terms_used=wood_terms,
        location_terms_used=location_terms,
    )


def build_search_request_for_city(
    city_name: str,
    lookup: FipsCityLookup,
    wood_keywords_config_path: str,
    years: int = 3,
    max_cities: int = 10,
    city_selection_strategy: str = "first",
) -> NewsSearchRequest:
    """
    High-level helper to build a NewsSearchRequest starting from a city name.

    Internally:
      - Resolves city -> FIPS using FipsCityLookup.
      - Then delegates to build_search_request_for_fips.

    Args:
        city_name: Input city name.
        lookup: FipsCityLookup instance.
        wood_keywords_config_path: Path to keyword YAML config.
        years: Number of years back for the date window.
        max_cities: Max number of city terms in the query.
        city_selection_strategy: Passed through to build_location_from_city.

    Returns:
        NewsSearchRequest.
    """
    # Use the non-interactive location builder for city.
    location = build_location_from_city(
        city_name,
        lookup,
        strategy=city_selection_strategy,
    )

    wood_keywords = load_wood_keywords(wood_keywords_config_path)
    location_terms = build_location_terms(location, max_cities=max_cities)
    wood_terms = build_wood_terms(wood_keywords)

    query = combine_terms_for_newsapi(location_terms, wood_terms)

    today = date.today()
    from_date = date(today.year - years, today.month, today.day)
    to_date = today

    return NewsSearchRequest(
        query=query,
        from_date=from_date,
        to_date=to_date,
        location=location,
        wood_terms_used=wood_terms,
        location_terms_used=location_terms,
    )
