import argparse
import os
from datetime import date

from uwe_news.pipeline import run_for_city, run_for_fips


def parse_args():
    parser = argparse.ArgumentParser(
        description="Test the full Phase 5+6 pipeline (city/FIPS → cached articles)."
    )

    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--city", type=str, help="City name to search (e.g. 'Dallas')")
    group.add_argument("--fips", type=str, help="FIPS code to search (e.g. '48113')")

    parser.add_argument(
        "--years",
        type=int,
        default=3,
        help="Conceptual number of years back (used by query builder; may be clamped).",
    )
    parser.add_argument(
        "--max-cities",
        type=int,
        default=10,
        help="Max number of city terms to include in the query (default: 10).",
    )
    parser.add_argument(
        "--csv-path",
        type=str,
        default="cleaned.csv",
        help="Path to the FIPS-to-cities CSV file (default: cleaned.csv).",
    )
    parser.add_argument(
        "--keywords-config",
        type=str,
        default="config/keywords.yml",
        help="Path to the wood keywords YAML config (default: config/keywords.yml).",
    )
    parser.add_argument(
        "--max-days-back",
        type=int,
        default=28,
        help=(
            "Clamp the date range to the last N days to stay within "
            "NewsAPI dev plan limits (default: 28)."
        ),
    )
    parser.add_argument(
        "--no-cache",
        action="store_true",
        help="Disable cache usage (always call NewsAPI).",
    )
    parser.add_argument(
        "--cache-freshness-days",
        type=int,
        default=7,
        help="Number of days cached results are considered fresh (default: 7).",
    )
    parser.add_argument(
        "--cache-db",
        type=str,
        default="uwe_cache.db",
        help="Path to the SQLite cache DB file (default: uwe_cache.db).",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=5,
        help="Max number of relevant articles to print (default: 5).",
    )

    return parser.parse_args()


def main():
    args = parse_args()

    if "NEWSAPI_KEY" not in os.environ:
        raise RuntimeError(
            "NEWSAPI_KEY environment variable is not set. "
            "Run: export NEWSAPI_KEY='your_api_key_here'"
        )

    print(f"Today is: {date.today()}")

    use_cache = not args.no_cache

    # Run the pipeline
    if args.city:
        print(f"\nRunning pipeline for city: {args.city!r}")
        result = run_for_city(
            city_name=args.city,
            csv_path=args.csv_path,
            wood_keywords_config_path=args.keywords_config,
            years=args.years,
            max_cities_in_query=args.max_cities,
            max_days_back=args.max_days_back,
            use_cache=use_cache,
            cache_freshness_days=args.cache_freshness_days,
            cache_db_path=args.cache_db,
        )
    else:
        print(f"\nRunning pipeline for FIPS: {args.fips!r}")
        result = run_for_fips(
            fips=args.fips,
            csv_path=args.csv_path,
            wood_keywords_config_path=args.keywords_config,
            years=args.years,
            max_cities_in_query=args.max_cities,
            max_days_back=args.max_days_back,
            use_cache=use_cache,
            cache_freshness_days=args.cache_freshness_days,
            cache_db_path=args.cache_db,
        )

    # Pretty-print the result
    print("\n=== Location ===")
    print(f"Location: {result.location_display_name}")
    print(f"FIPS:     {result.fips}")
    print(f"State:    {result.state_name}")
    print(f"Cities (sample): {result.cities[:10]}")

    print("\n=== Cache Info ===")
    print(f"Used cache this run: {result.used_cache}")
    if result.cache_last_refreshed_at:
        print(f"Cache last refreshed at (UTC): {result.cache_last_refreshed_at}")
    else:
        print("Cache last refreshed at (UTC): None")

    print("\n=== Search Request ===")
    sr = result.search_request
    print(f"Query: {sr.query}")
    print(f"Original from_date: {sr.from_date}")
    print(f"Original to_date:   {sr.to_date}")
    print(f"Location terms used ({len(sr.location_terms_used)}):")
    for t in sr.location_terms_used:
        print(f"  {t}")
    print(f"Wood terms used ({len(sr.wood_terms_used)}):")
    for t in sr.wood_terms_used:
        print(f"  {t}")

    print("\n=== API/Cache Results ===")
    print(f"Total articles (from API or cache): {result.total_articles_from_api}")
    print(f"Relevant articles:                  {len(result.relevant_articles)}")
    print(f"Irrelevant (filtered):              {result.irrelevant_count}")

    print(f"\n=== Showing up to {args.limit} relevant articles ===")
    for art in result.relevant_articles[: args.limit]:
        print(f"[{art.published_at.date()}] {art.title} – {art.source_name}")
        print(f"  {art.url}")
        print()


if __name__ == "__main__":
    main()