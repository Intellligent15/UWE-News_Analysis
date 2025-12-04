import argparse
from datetime import date
from datetime import timedelta # not needed for final
import os

from uwe_news.geo_lookup import FipsCityLookup
from uwe_news.news_client import NewsApiOrgClient
from uwe_news.query_builder import (
    build_search_request_for_city,
    build_search_request_for_fips,
)


def parse_args():
    parser = argparse.ArgumentParser(
        description="Test the query builder + NewsAPI integration."
    )

    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--city", type=str, help="City name to search (e.g. 'Dallas')")
    group.add_argument("--fips", type=str, help="FIPS code to search (e.g. '48113')")

    parser.add_argument(
        "--years",
        type=int,
        default=3,
        help="Number of years back for the search window (default: 3)",
    )
    parser.add_argument(
        "--max-cities",
        type=int,
        default=10,
        help="Max number of city terms to include in the query (default: 10)",
    )
    parser.add_argument(
        "--csv-path",
        type=str,
        default="cleaned.csv",
        help="Path to the FIPS-to-cities CSV file (default: cleaned.csv)",
    )
    parser.add_argument(
        "--keywords-config",
        type=str,
        default="config/keywords.yml",
        help="Path to the wood keywords YAML config (default: config/keywords.yml)",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=5,
        help="Max number of articles to print (default: 5)",
    )

    return parser.parse_args()


def main():
    args = parse_args()

    # Sanity check: make sure API key is set
    if "NEWSAPI_KEY" not in os.environ:
        raise RuntimeError(
            "NEWSAPI_KEY environment variable is not set. "
            "Run: export NEWSAPI_KEY='your_api_key_here'"
        )

    # 1. Initialize lookup and news client
    print(f"Loading FIPS/city data from: {args.csv_path}")
    lookup = FipsCityLookup(args.csv_path)

    client = NewsApiOrgClient()

    # 2. Build the NewsSearchRequest (city or FIPS path)
    if args.city:
        print(f"\nBuilding search request for city: {args.city!r}")
        search_request = build_search_request_for_city(
            city_name=args.city,
            lookup=lookup,
            wood_keywords_config_path=args.keywords_config,
            years=args.years,
            max_cities=args.max_cities,
        )
    else:
        print(f"\nBuilding search request for FIPS: {args.fips!r}")
        search_request = build_search_request_for_fips(
            fips=args.fips,
            lookup=lookup,
            wood_keywords_config_path=args.keywords_config,
            years=args.years,
            max_cities=args.max_cities,
        )

    # 3. Print out the constructed request details
    loc = search_request.location
    print("\n=== Location ===")
    print(f"FIPS:        {loc.fips}")
    print(f"County name: {loc.county_name}")
    print(f"State name:  {loc.state_name}")
    print(f"Cities (sample): {loc.cities[:10]}")

    print("\n=== Date Range ===")
    print(f"From: {search_request.from_date}  To: {search_request.to_date}")
    print(f"Today is: {date.today()}")

    print("\n=== Location Terms Used ===")
    for t in search_request.location_terms_used:
        print(f"  {t}")

    print("\n=== Wood Terms Used ===")
    for t in search_request.wood_terms_used:
        print(f"  {t}")

    print("\n=== Final Query String (q) ===")
    print(search_request.query)

    # 4. Actually call NewsAPI.org
    print("\nCalling NewsAPI.org...")
    #lines to work with free tier 28 days range
    today = date.today()
    search_request.from_date = today - timedelta(days=28)  # dev-plan-safe window
    search_request.to_date = today

    articles = client.search(
        query=search_request.query,
        from_date=search_request.from_date,
        to_date=search_request.to_date,
    )

    print(f"\nFound {len(articles)} articles from NewsAPI.org.")

    # 5. Print a few example articles
    print(f"\n=== Showing up to {args.limit} articles ===")
    for article in articles[: args.limit]:
        print(f"[{article.published_at.date()}] {article.title} – {article.source_name}")
        print(f"  {article.url}")
        print()


if __name__ == "__main__":
    main()