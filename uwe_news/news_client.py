from __future__ import annotations

import os
from dataclasses import dataclass
from datetime import date, datetime
from typing import List, Optional, Protocol

import requests


# ----------------- Data model ----------------- #

@dataclass
class Article:
    """
    Normalized representation of a news article returned by any news client.
    """
    title: str
    description: Optional[str]
    content: Optional[str]
    url: str
    source_name: str
    published_at: datetime


# ----------------- Abstract interface ----------------- #

class NewsClient(Protocol):
    """
    Abstract interface for a news client.

    Your pipeline code should depend on this interface only, not on the
    concrete NewsApiOrgClient implementation. That way you can swap out
    providers later if needed.
    """
    def search(self, query: str, from_date: date, to_date: date) -> List[Article]:
        ...


# ----------------- NewsAPI.org implementation ----------------- #

class NewsApiOrgClient:
    """
    Concrete implementation of NewsClient using https://newsapi.org/v2/everything

    Notes:
      - Uses the 'everything' endpoint.
      - Supports pagination up to the provider's limits.
      - Does NOT fetch full article text, only what NewsAPI provides
        (title, description, partial content, URL, source, publishedAt).
    """

    BASE_URL = "https://newsapi.org/v2/everything"
    DEFAULT_PAGE_SIZE = 10  # NewsAPI max page size

    def __init__(
        self,
        api_key: Optional[str] = None,
        session: Optional[requests.Session] = None,
        language: str = "en",
        sort_by: str = "relevancy",
        max_pages: int = 1,
    ) -> None:
        """
        Args:
            api_key: Your NewsAPI.org API key. If None, will read from
                     the NEWSAPI_KEY environment variable.
            session: Optional requests.Session for connection reuse / testing.
            language: Language filter for articles ("en" by default).
            sort_by: One of "relevancy", "popularity", "publishedAt".
            max_pages: Safety cap on pages to fetch per query to avoid
                       accidentally hammering the API.
        """
        self.api_key = api_key or os.getenv("NEWSAPI_KEY")
        if not self.api_key:
            raise ValueError(
                "NewsApiOrgClient: API key not provided and NEWSAPI_KEY env var not set."
            )

        self.session = session or requests.Session()
        self.language = language
        self.sort_by = sort_by
        self.max_pages = max_pages

    def search(self, query: str, from_date: date, to_date: date) -> List[Article]:
        """
        Search for articles matching `query` between from_date and to_date.

        Returns:
            List[Article]: All fetched articles (may be truncated by max_pages).

        Raises:
            requests.HTTPError for HTTP-related issues.
            ValueError for obvious misconfigurations.
        """
        all_articles: List[Article] = []
        page = 1

        while page <= self.max_pages:
            params = {
                "q": query,
                "from": from_date.isoformat(),
                "to": to_date.isoformat(),
                "language": self.language,
                "sortBy": self.sort_by,
                "pageSize": self.DEFAULT_PAGE_SIZE,
                "page": page,
                "apiKey": self.api_key,
            }

            resp = self.session.get(self.BASE_URL, params=params, timeout=15)
            resp.raise_for_status()
            data = resp.json()

            api_articles = data.get("articles", [])
            if not api_articles:
                break

            for a in api_articles:
                published_raw = a.get("publishedAt")
                if published_raw:
                    # Example format: "2024-01-01T12:34:56Z"
                    published_at = datetime.fromisoformat(
                        published_raw.replace("Z", "+00:00")
                    )
                else:
                    published_at = datetime.min

                all_articles.append(
                    Article(
                        title=a.get("title") or "",
                        description=a.get("description"),
                        content=a.get("content"),
                        url=a.get("url"),
                        source_name=(a.get("source") or {}).get("name", ""),
                        published_at=published_at,
                    )
                )

            total_results = data.get("totalResults", 0)

            # If we've fetched as many as they say exist, stop.
            if len(all_articles) >= total_results:
                break

            page += 1

        return all_articles