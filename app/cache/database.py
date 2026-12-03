from __future__ import annotations

import os
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path

from app.cache.objects import Capture, Page, Query, Resource
from app.cache.schema import SCHEMA_SQL

APP_NAME = "RetroNetGateway"


def get_app_data_dir() -> Path:
    env_override = os.environ.get("RETRONET_DATA_DIR")
    if env_override:
        data_dir = Path(env_override)
    elif sys.platform == "win32":
        local_app_data = os.environ.get("LOCALAPPDATA")
        data_dir = (
            Path(local_app_data)
            if local_app_data
            else Path.home() / "AppData" / "Local"
        ) / APP_NAME
    elif sys.platform == "darwin":
        data_dir = Path("~/Library/Application Support").expanduser() / APP_NAME
    else:
        xdg_data_home = os.environ.get("XDG_DATA_HOME")
        data_dir = (
            Path(xdg_data_home).expanduser() / APP_NAME.lower()
            if xdg_data_home
            else Path.home() / ".local" / "share" / APP_NAME.lower()
        )

    data_dir.mkdir(parents=True, exist_ok=True)
    return data_dir


def get_data_dir() -> Path:
    return get_app_data_dir() / "data"


def get_db_file() -> Path:
    return get_data_dir() / "retronet.db"


def get_db_wal_file() -> Path:
    return get_data_dir() / "retronet.db-wal"


def get_db_shm_file() -> Path:
    return get_data_dir() / "retronet.db-shm"


def delete_db_files() -> None:
    data_dir = get_data_dir()
    db_file = get_db_file()
    db_wal_file = get_db_wal_file()
    db_shm_file = get_db_shm_file()

    data_dir.mkdir(parents=True, exist_ok=True)
    db_file.unlink(missing_ok=True)
    db_wal_file.unlink(missing_ok=True)
    db_shm_file.unlink(missing_ok=True)
    print("Deleted DB files successfully")


def get_connection() -> sqlite3.Connection:
    data_dir = get_data_dir()
    db_file = get_db_file()
    data_dir.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_file, timeout=30.0)
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.row_factory = sqlite3.Row
    return conn


def _capture_from_row(
    capture_id: int,
    query_id: int,
    title: str,
    url: str,
    timestamp: str,
    snippet: str,
) -> Capture:
    return Capture.from_dict(
        {
            "capture_id": capture_id,
            "query_id": query_id,
            "title": title,
            "url": url,
            "timestamp": timestamp,
            "snippet": snippet,
        }
    )


def _load_captures(cursor: sqlite3.Cursor, query_id: int) -> list[Capture]:
    cursor.execute(
        """
        SELECT id, query_id, title, url, timestamp, snippet
        FROM archived_captures
        WHERE query_id = ?
        ORDER BY id
        """,
        (query_id,),
    )
    return [
        _capture_from_row(
            row["id"],
            row["query_id"],
            row["title"],
            row["url"],
            row["timestamp"],
            row["snippet"],
        )
        for row in cursor.fetchall()
    ]


def initialize_database() -> None:
    conn = get_connection()

    try:
        cursor = conn.cursor()
        cursor.executescript(SCHEMA_SQL)
        conn.commit()
        print("Database initialized")

    finally:
        conn.close()


def _save_query_row(cursor: sqlite3.Cursor, query: str) -> int:
    cursor.execute(
        "INSERT INTO archived_queries (query) VALUES (?) ON CONFLICT(query) DO NOTHING",
        (query,),
    )
    cursor.execute(
        "SELECT id FROM archived_queries WHERE query = ?",
        (query,),
    )
    return cursor.fetchone()["id"]


def _insert_captures(
    cursor: sqlite3.Cursor, query_id: int, captures: list[Capture]
) -> list[Capture]:
    saved = []

    for capture in captures:
        cursor.execute(
            """
            INSERT INTO archived_captures (
                query_id, title, url, timestamp, snippet
            )
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(query_id, url) DO UPDATE SET
                title = excluded.title,
                timestamp = excluded.timestamp,
                snippet = excluded.snippet
            RETURNING id
            """,
            (
                query_id,
                capture.title,
                capture.url,
                capture.timestamp.isoformat(),
                capture.snippet,
            ),
        )
        capture_id = cursor.fetchone()["id"]

        saved.append(
            Capture(
                capture_id=capture_id,
                query_id=query_id,
                title=capture.title,
                url=capture.url,
                timestamp=capture.timestamp,
                snippet=capture.snippet,
            )
        )

    return saved


def save_query(query: str) -> int:
    conn = get_connection()

    try:
        query_id = _save_query_row(conn.cursor(), query)
        conn.commit()

    finally:
        conn.close()

    return query_id


def save_query_results(query: str, captures: list[Capture]) -> Query:
    conn = get_connection()

    try:
        cursor = conn.cursor()
        query_id = _save_query_row(cursor, query)
        saved = _insert_captures(cursor, query_id, captures)
        conn.commit()

    finally:
        conn.close()

    return Query(query_id=query_id, query=query, captures=saved)


def save_captures(query_id: int, captures: list[Capture]) -> list[Capture]:
    conn = get_connection()

    try:
        saved = _insert_captures(conn.cursor(), query_id, captures)
        conn.commit()

    finally:
        conn.close()

    return saved


def save_capture(query_id: int, capture: Capture) -> int:
    return save_captures(query_id, [capture])[0].capture_id


def save_page(url: str, resource_id: int | None = None) -> int:
    conn = get_connection()

    try:
        cursor = conn.cursor()

        cursor.execute(
            """
            INSERT INTO archived_pages (url, resource_id)
            VALUES (?, ?)
            ON CONFLICT(url) DO UPDATE SET
                resource_id = COALESCE(excluded.resource_id, archived_pages.resource_id)
            RETURNING id
            """,
            (url, resource_id),
        )
        page_id = cursor.fetchone()["id"]

        conn.commit()

    finally:
        conn.close()

    return page_id


def _resource_from_row(row: sqlite3.Row) -> Resource:
    return Resource.from_dict(
        {
            "resource_id": row["id"],
            "url": row["url"],
            "content_type": row["content_type"],
            "sha256": row["sha256"],
            "size": row["size"],
            "path": row["path"],
            "fetched_at": row["fetched_at"],
        }
    )


def save_resource(
    url: str, content_type: str, sha256: str, size: int, path: str
) -> Resource:
    conn = get_connection()
    fetched_at = datetime.now(timezone.utc)

    try:
        cursor = conn.cursor()
        cursor.execute(
            """
            INSERT INTO archived_resources (
                url, content_type, sha256, size, path, fetched_at
            )
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(url) DO UPDATE SET
                content_type = excluded.content_type,
                sha256 = excluded.sha256,
                size = excluded.size,
                path = excluded.path,
                fetched_at = excluded.fetched_at
            RETURNING id
            """,
            (url, content_type, sha256, size, path, fetched_at.isoformat()),
        )
        resource_id = cursor.fetchone()["id"]
        conn.commit()

    finally:
        conn.close()

    return Resource(
        resource_id=resource_id,
        url=url,
        content_type=content_type,
        sha256=sha256,
        size=size,
        path=path,
        fetched_at=fetched_at,
    )


def get_resource_by_url(url: str) -> Resource | None:
    conn = get_connection()

    try:
        cursor = conn.cursor()
        cursor.execute(
            """
            SELECT id, url, content_type, sha256, size, path, fetched_at
            FROM archived_resources
            WHERE url = ?
            """,
            (url,),
        )
        row = cursor.fetchone()
        if row is None:
            return None

        resource = _resource_from_row(row)

    finally:
        conn.close()

    return resource


def save_miss(url: str) -> None:
    conn = get_connection()
    checked_at = datetime.now(timezone.utc)

    try:
        cursor = conn.cursor()
        cursor.execute(
            """
            INSERT INTO archived_misses (url, checked_at)
            VALUES (?, ?)
            ON CONFLICT(url) DO UPDATE SET
                checked_at = excluded.checked_at
            """,
            (url, checked_at.isoformat()),
        )
        conn.commit()

    finally:
        conn.close()


def has_miss(url: str) -> bool:
    conn = get_connection()

    try:
        cursor = conn.cursor()
        cursor.execute("SELECT 1 FROM archived_misses WHERE url = ?", (url,))
        found = cursor.fetchone() is not None

    finally:
        conn.close()

    return found


def get_queries() -> list[Query]:
    conn = get_connection()

    try:
        cursor = conn.cursor()

        cursor.execute(
            """
            SELECT id, query
            FROM archived_queries
            ORDER BY id
            """
        )
        query_rows = cursor.fetchall()

        queries = [
            Query.from_dict(
                {
                    "query_id": row["id"],
                    "query": row["query"],
                    "captures": _load_captures(cursor, row["id"]),
                }
            )
            for row in query_rows
        ]

    finally:
        conn.close()

    return queries


def get_query_by_id(id: int) -> Query | None:
    conn = get_connection()

    try:
        cursor = conn.cursor()
        cursor.execute(
            "SELECT id, query FROM archived_queries WHERE id = ?",
            (id,),
        )

        query_tuple = cursor.fetchone()
        if query_tuple is None:
            return None

        query = Query.from_dict(
            {
                "query_id": query_tuple["id"],
                "query": query_tuple["query"],
                "captures": _load_captures(cursor, query_tuple["id"]),
            }
        )

    finally:
        conn.close()

    return query


def get_query_by_query(query: str) -> Query | None:
    conn = get_connection()

    try:
        cursor = conn.cursor()
        cursor.execute(
            "SELECT id FROM archived_queries WHERE query = ?",
            (query,),
        )

        row = cursor.fetchone()
        if row is None:
            return None

        query_id = row["id"]

    finally:
        conn.close()

    return get_query_by_id(query_id)


def get_captures() -> list[Capture]:
    conn = get_connection()

    try:
        cursor = conn.cursor()
        cursor.execute(
            """
            SELECT id, query_id, title, url, timestamp, snippet
            FROM archived_captures
            ORDER BY id
            """
        )
        captures = [
            _capture_from_row(
                row["id"],
                row["query_id"],
                row["title"],
                row["url"],
                row["timestamp"],
                row["snippet"],
            )
            for row in cursor.fetchall()
        ]

    finally:
        conn.close()

    return captures


def get_capture_by_id(id: int) -> Capture | None:
    conn = get_connection()

    try:
        cursor = conn.cursor()
        cursor.execute(
            """
            SELECT id, query_id, title, url, timestamp, snippet
            FROM archived_captures
            WHERE id = ?
            """,
            (id,),
        )
        row = cursor.fetchone()
        if row is None:
            return None

        capture = _capture_from_row(
            row["id"],
            row["query_id"],
            row["title"],
            row["url"],
            row["timestamp"],
            row["snippet"],
        )

    finally:
        conn.close()

    return capture


def _page_from_row(row: sqlite3.Row) -> Page:
    return Page.from_dict(
        {
            "page_id": row["id"],
            "url": row["url"],
            "resource_id": row["resource_id"],
        }
    )


def get_pages() -> list[Page]:
    conn = get_connection()

    try:
        cursor = conn.cursor()
        cursor.execute(
            """
            SELECT id, url, resource_id
            FROM archived_pages
            ORDER BY id
            """
        )
        pages = [_page_from_row(row) for row in cursor.fetchall()]

    finally:
        conn.close()

    return pages


def get_page_by_id(id: int) -> Page | None:
    conn = get_connection()

    try:
        cursor = conn.cursor()
        cursor.execute(
            "SELECT id, url, resource_id FROM archived_pages WHERE id = ?",
            (id,),
        )

        page_tuple = cursor.fetchone()
        if page_tuple is None:
            return None

        page = _page_from_row(page_tuple)

    finally:
        conn.close()

    return page


def get_page_by_url(url: str) -> Page | None:
    conn = get_connection()

    try:
        cursor = conn.cursor()
        cursor.execute(
            "SELECT id FROM archived_pages WHERE url = ?",
            (url,),
        )

        row = cursor.fetchone()
        if row is None:
            return None

        page_id = row["id"]

    finally:
        conn.close()

    return get_page_by_id(page_id)
