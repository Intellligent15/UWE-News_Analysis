from __future__ import annotations

import os
import sqlite3
from dataclasses import dataclass
from datetime import datetime, date
from typing import List, Optional, Tuple

from uwe_news.news_client import Article


@dataclass
class CachedResult:
    """Represents a cached query result and its articles."""
    fips: str
    from_date: date
    to_date: date
    query_string: str
    last_refreshed_at: datetime
    articles: List[Article]


class CacheStore:
    """
    SQLite-backed cache for NewsAPI query results, keyed by:
        (fips, from_date, to_date)

    This is intentionally simple and tailored for this project.
    """

    def __init__(self, db_path: str = "uwe_cache.db") -> None:
        self.db_path = db_path
        # Ensure directory exists if db_path includes a folder
        dir_name = os.path.dirname(db_path)
        if dir_name and not os.path.exists(dir_name):
            os.makedirs(dir_name, exist_ok=True)
        self._init_db()

    # ------------- Internal helpers -------------

    def _get_conn(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self) -> None:
        conn = self._get_conn()
        try:
            cur = conn.cursor()

            # Queries table
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS queries (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    fips TEXT NOT NULL,
                    from_date TEXT NOT NULL,
                    to_date TEXT NOT NULL,
                    query_string TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    last_refreshed_at TEXT NOT NULL,
                    UNIQUE(fips, from_date, to_date)
                )
                """
            )

            # Articles table
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS articles (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    query_id INTEGER NOT NULL,
                    title TEXT NOT NULL,
                    description TEXT,
                    content TEXT,
                    url TEXT,
                    source_name TEXT,
                    published_at TEXT,
                    FOREIGN KEY(query_id) REFERENCES queries(id) ON DELETE CASCADE
                )
                """
            )

            conn.commit()
        finally:
            conn.close()

    # ------------- Public API -------------

    def get_cached_result(
        self,
        fips: str,
        from_date: date,
        to_date: date,
    ) -> Optional[CachedResult]:
        """
        Return a CachedResult for the given (fips, from_date, to_date),
        or None if no cache entry exists.
        """
        conn = self._get_conn()
        try:
            cur = conn.cursor()
            fd = from_date.isoformat()
            td = to_date.isoformat()

            cur.execute(
                """
                SELECT * FROM queries
                WHERE fips = ? AND from_date = ? AND to_date = ?
                """,
                (fips, fd, td),
            )
            row = cur.fetchone()
            if row is None:
                return None

            query_id = row["id"]
            query_string = row["query_string"]
            last_refreshed_at = datetime.fromisoformat(row["last_refreshed_at"])

            # Fetch articles
            cur.execute(
                """
                SELECT * FROM articles
                WHERE query_id = ?
                ORDER BY published_at DESC
                """,
                (query_id,),
            )
            article_rows = cur.fetchall()

            articles: List[Article] = []
            for a in article_rows:
                published_raw = a["published_at"]
                if published_raw:
                    published_at = datetime.fromisoformat(published_raw)
                else:
                    published_at = datetime.min
                articles.append(
                    Article(
                        title=a["title"] or "",
                        description=a["description"],
                        content=a["content"],
                        url=a["url"],
                        source_name=a["source_name"] or "",
                        published_at=published_at,
                    )
                )

            return CachedResult(
                fips=row["fips"],
                from_date=from_date,
                to_date=to_date,
                query_string=query_string,
                last_refreshed_at=last_refreshed_at,
                articles=articles,
            )
        finally:
            conn.close()

    def save_result(
        self,
        fips: str,
        from_date: date,
        to_date: date,
        query_string: str,
        articles: List[Article],
    ) -> None:
        """
        Insert or update a cached result for (fips, from_date, to_date).
        """
        conn = self._get_conn()
        try:
            cur = conn.cursor()
            fd = from_date.isoformat()
            td = to_date.isoformat()
            now_iso = datetime.utcnow().isoformat()

            # Upsert query row
            cur.execute(
                """
                INSERT INTO queries (fips, from_date, to_date, query_string,
                                     created_at, last_refreshed_at)
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(fips, from_date, to_date)
                DO UPDATE SET
                    query_string = excluded.query_string,
                    last_refreshed_at = excluded.last_refreshed_at
                """,
                (fips, fd, td, query_string, now_iso, now_iso),
            )

            # Get query_id
            cur.execute(
                """
                SELECT id FROM queries
                WHERE fips = ? AND from_date = ? AND to_date = ?
                """,
                (fips, fd, td),
            )
            row = cur.fetchone()
            if row is None:
                raise RuntimeError("Failed to retrieve query_id after upsert.")
            query_id = row["id"]

            # Clear existing articles for this query_id
            cur.execute("DELETE FROM articles WHERE query_id = ?", (query_id,))

            # Insert new articles
            for art in articles:
                cur.execute(
                    """
                    INSERT INTO articles (
                        query_id, title, description, content, url,
                        source_name, published_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        query_id,
                        art.title,
                        art.description,
                        art.content,
                        art.url,
                        art.source_name,
                        art.published_at.isoformat(),
                    ),
                )

            conn.commit()
        finally:
            conn.close()