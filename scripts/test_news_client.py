from datetime import date, timedelta

from uwe_news.news_client import NewsApiOrgClient

def main():
    client = NewsApiOrgClient()
    today = date.today()
    from_date = today - timedelta(days=7)

    query = '"Dallas, TX" AND ("reclaimed wood" OR "wood recycling" OR "wood reuse")' # gives 0 results but expected
    articles = client.search(query=query, from_date=from_date, to_date=today)

    print(f"Found {len(articles)} articles")
    for a in articles[:5]:
        print(f"[{a.published_at.date()}] {a.title} – {a.source_name}")
        print(f"  {a.url}")
        print()

if __name__ == "__main__":
    main()