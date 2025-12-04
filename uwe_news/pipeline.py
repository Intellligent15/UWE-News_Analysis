from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta, datetime
from typing import List, Optional

from uwe_news.geo_lookup import FipsCityLookup
from uwe_news.news_client import NewsApiOrgClient, Article
from uwe_news.query_builder import (
    build_search_request_for_city,
    build_search_request_for_fips,
    NewsSearchRequest,
)
from uwe_news.cache_store import CacheStore, CachedResult


# ----------------- Result model ----------------- #

@dataclass
class PipelineResult:
    """
    End-to-end result for a pipeline run.

    This is what your CLI and future dashboard will consume.
    """
    location_display_name: str
    fips: str
    state_name: str
    cities: List[str]

    search_request: NewsSearchRequest

    total_articles_from_api: int
    relevant_articles: List[Article]
    irrelevant_count: int

    # Extra debug/meta info
    used_cache: bool
    cache_last_refreshed_at: Optional[datetime]


# ----------------- Relevance filtering ----------------- #

def _strip_quotes(term: str) -> str:
    """
    Turn '"wood reuse"' -> 'wood reuse'.
    """
    t = term.strip()
    if t.startswith('"') and t.endswith('"') and len(t) >= 2:
        return t[1:-1]
    return t


def _filter_relevant_articles(
    articles: List[Article],
    wood_terms_used: List[str],
) -> List[Article]:
    """
    Very simple relevance filter:
    - Combine title + description + content into one lowercase blob
    - Mark article "relevant" if any wood term appears as a substring

    wood_terms_used are quoted terms like '"wood reuse"' so we strip quotes.
    """
    phrases = [_strip_quotes(t).lower() for t in wood_terms_used if t.strip()]

    relevant: List[Article] = []

    for art in articles:
        text_parts = [
            art.title or "",
            art.description or "",
            art.content or "",
        ]
        text = " ".join(text_parts).lower()

        if any(phrase in text for phrase in phrases):
            relevant.append(art)

    return relevant


# ----------------- Internal runner ----------------- #

def _run_pipeline_with_search_request(
    search_request: NewsSearchRequest,
    news_client: Optional[NewsApiOrgClient] = None,
    max_days_back: Optional[int] = None,
    use_cache: bool = True,
    cache_freshness_days: int = 7,
    cache_db_path: str = "uwe_cache.db",
) -> PipelineResult:
    """
    Core pipeline logic once we already have a NewsSearchRequest.

    Now supports optional SQLite caching and date clamping.

    Args:
        search_request: Built NewsSearchRequest from query_builder.
        news_client: Optional shared NewsApiOrgClient instance.
        max_days_back: If set, clamp the date range to the last N days. This
                       is very useful when using the NewsAPI free/dev plan.
        use_cache: If True, check/save results in the cache.
        cache_freshness_days: Number of days for which a cached query is
                              considered "fresh" and will be reused.
        cache_db_path: Path to the SQLite cache database file.
    """
    client = news_client or NewsApiOrgClient()

    loc = search_request.location
    fips = loc.fips

    # Determine effective date range
    if max_days_back is not None and max_days_back > 0:
        today = date.today()
        effective_from_date = today - timedelta(days=max_days_back)
        effective_to_date = today
    else:
        effective_from_date = search_request.from_date
        effective_to_date = search_request.to_date

    cache = CacheStore(cache_db_path)
    used_cache = False
    cache_last_refreshed_at: Optional[datetime] = None
    articles: List[Article] = []

    # 1. Try cache
    if use_cache:
        cached: Optional[CachedResult] = cache.get_cached_result(
            fips=fips,
            from_date=effective_from_date,
            to_date=effective_to_date,
        )
        if cached is not None:
            # Check freshness
            age_days = (datetime.utcnow() - cached.last_refreshed_at).days
            if age_days <= cache_freshness_days:
                # Cache hit & fresh
                used_cache = True
                cache_last_refreshed_at = cached.last_refreshed_at
                articles = cached.articles

    # 2. If no fresh cache, call NewsAPI and save
    if not articles:
        # Fetch from NewsAPI.org
        articles = client.search(
            query=search_request.query,
            from_date=effective_from_date,
            to_date=effective_to_date,
        )

        if use_cache:
            cache.save_result(
                fips=fips,
                from_date=effective_from_date,
                to_date=effective_to_date,
                query_string=search_request.query,
                articles=articles,
            )
            cache_last_refreshed_at = datetime.utcnow()
            used_cache = False  # This run used the API, but now cache is populated

    # 3. Apply relevance filtering
    relevant_articles = _filter_relevant_articles(
        articles,
        search_request.wood_terms_used,
    )

    # 4. Build PipelineResult
    location_display_name = loc.display_name

    return PipelineResult(
        location_display_name=location_display_name,
        fips=fips,
        state_name=loc.state_name,
        cities=loc.cities,
        search_request=search_request,
        total_articles_from_api=len(articles),
        relevant_articles=relevant_articles,
        irrelevant_count=len(articles) - len(relevant_articles),
        used_cache=used_cache,
        cache_last_refreshed_at=cache_last_refreshed_at,
    )


# ----------------- Public entry points ----------------- #

def run_for_city(
    city_name: str,
    csv_path: str = "cleaned.csv",
    wood_keywords_config_path: str = "config/keywords.yml",
    years: int = 3,
    max_cities_in_query: int = 10,
    max_days_back: Optional[int] = None,
    news_client: Optional[NewsApiOrgClient] = None,
    use_cache: bool = True,
    cache_freshness_days: int = 7,
    cache_db_path: str = "uwe_cache.db",
) -> PipelineResult:
    """
    End-to-end pipeline entry: start from a city/town name.
    """
    lookup = FipsCityLookup(csv_path)

    search_request = build_search_request_for_city(
        city_name=city_name,
        lookup=lookup,
        wood_keywords_config_path=wood_keywords_config_path,
        years=years,
        max_cities=max_cities_in_query,
    )

    return _run_pipeline_with_search_request(
        search_request=search_request,
        news_client=news_client,
        max_days_back=max_days_back,
        use_cache=use_cache,
        cache_freshness_days=cache_freshness_days,
        cache_db_path=cache_db_path,
    )


def run_for_fips(
    fips: str,
    csv_path: str = "cleaned.csv",
    wood_keywords_config_path: str = "config/keywords.yml",
    years: int = 3,
    max_cities_in_query: int = 10,
    max_days_back: Optional[int] = None,
    news_client: Optional[NewsApiOrgClient] = None,
    use_cache: bool = True,
    cache_freshness_days: int = 7,
    cache_db_path: str = "uwe_cache.db",
) -> PipelineResult:
    """
    End-to-end pipeline entry: start from a FIPS code.
    """
    lookup = FipsCityLookup(csv_path)

    search_request = build_search_request_for_fips(
        fips=fips,
        lookup=lookup,
        wood_keywords_config_path=wood_keywords_config_path,
        years=years,
        max_cities=max_cities_in_query,
    )

    return _run_pipeline_with_search_request(
        search_request=search_request,
        news_client=news_client,
        max_days_back=max_days_back,
        use_cache=use_cache,
        cache_freshness_days=cache_freshness_days,
        cache_db_path=cache_db_path,
    )