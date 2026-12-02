from __future__ import annotations

import os
import sqlite3
import sys
from pathlib import Path

from app.cache.objects import Page, Query
from app.cache.schema import SCHEMA_SQL

APP_NAME = "RetroNetGateway"


def get_app_data_dir() -> Path:
    env_override = os.environ.get("RETRONET_DATA_DIR")
    if env_override:
        data_dir = Path(env_override)
    elif sys.platform == "win32":
        program_data = os.environ.get("LOCALAPPDATA", r"C:\ProgramData")
        data_dir = Path(program_data) / APP_NAME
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


def get_connection() -> sqlite3.Connection:
    data_dir = get_data_dir()
    db_file = get_db_file()
    data_dir.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_file)
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.row_factory = sqlite3.Row
    return conn


def initialize_database() -> None:
    conn = get_connection()

    try:
        cursor = conn.cursor()
        cursor.executescript(SCHEMA_SQL)
        conn.commit()

    finally:
        conn.close()


def save_query(query: str) -> int:
    conn = get_connection()

    try:
        cursor = conn.cursor()

        cursor.execute(
            "INSERT INTO archived_queries (query) VALUES (?) ON CONFLICT(query) DO NOTHING",
            (query,),
        )

        cursor.execute(
            "SELECT id FROM archived_queries WHERE query = ?",
            (query,),
        )
        query_id = cursor.fetchone()["id"]

        conn.commit()

    finally:
        conn.close()

    return query_id


def save_page(url: str, query_id: int | None = None) -> int:
    conn = get_connection()

    try:
        cursor = conn.cursor()

        cursor.execute(
            """
            INSERT INTO archived_pages (url)
            VALUES (?)
            ON CONFLICT(url) DO NOTHING
            """,
            (url,),
        )

        cursor.execute(
            "SELECT id FROM archived_pages WHERE url = ?",
            (url,),
        )
        page_id = cursor.fetchone()["id"]

        if query_id is not None:
            cursor.execute(
                """
                INSERT INTO archived_query_pages (query_id, page_id)
                VALUES (?, ?)
                ON CONFLICT DO NOTHING
                """,
                (query_id, page_id),
            )

        conn.commit()

    finally:
        conn.close()

    return page_id


def get_queries() -> list[Query]:
    conn = get_connection()

    try:
        cursor = conn.cursor()

        cursor.execute(
            """
            SELECT
                archived_queries.id AS query_id,
                archived_queries.query,
                archived_pages.url
            FROM archived_queries
            LEFT JOIN archived_query_pages
                ON archived_query_pages.query_id = archived_queries.id
            LEFT JOIN archived_pages
                ON archived_pages.id = archived_query_pages.page_id
            ORDER BY archived_queries.id, archived_pages.id
            """
        )

        queries = []
        grouped: dict[int, dict] = {}

        for row in cursor.fetchall():
            query_id = row["query_id"]
            if query_id not in grouped:
                grouped[query_id] = {
                    "query_id": query_id,
                    "query": row["query"],
                    "urls": [],
                }
                queries.append(grouped[query_id])

            if row["url"] is not None:
                grouped[query_id]["urls"].append(row["url"])

    finally:
        conn.close()

    return [Query.from_dict(query) for query in queries]


def get_query_by_id(id: int) -> Query | None:
    conn = get_connection()

    try:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM archived_queries WHERE id = ?", (id,))

        query_tuple = cursor.fetchone()
        if query_tuple is None:
            return None

        cursor.execute(
            """
            SELECT archived_pages.url
            FROM archived_query_pages
            JOIN archived_pages
                ON archived_pages.id = archived_query_pages.page_id
            WHERE archived_query_pages.query_id = ?
            ORDER BY archived_pages.id
            """,
            (query_tuple["id"],),
        )

        urls = [url_row["url"] for url_row in cursor.fetchall()]
        query = Query.from_dict(
            {
                "query_id": query_tuple["id"],
                "query": query_tuple["query"],
                "urls": urls,
            }
        )

    finally:
        conn.close()

    return query


def get_pages() -> list[Page]:
    conn = get_connection()

    try:
        cursor = conn.cursor()

        cursor.execute(
            """
            SELECT
                archived_pages.id AS page_id,
                archived_pages.url,
                archived_query_pages.query_id
            FROM archived_pages
            LEFT JOIN archived_query_pages
                ON archived_query_pages.page_id = archived_pages.id
            ORDER BY archived_pages.id, archived_query_pages.query_id
            """
        )

        pages = []
        grouped: dict[int, dict] = {}

        for row in cursor.fetchall():
            page_id = row["page_id"]
            if page_id not in grouped:
                grouped[page_id] = {
                    "page_id": page_id,
                    "url": row["url"],
                    "query_ids": [],
                }
                pages.append(grouped[page_id])

            if row["query_id"] is not None:
                grouped[page_id]["query_ids"].append(row["query_id"])

    finally:
        conn.close()

    return [Page.from_dict(page) for page in pages]


def get_page_by_id(id: int) -> Page | None:
    conn = get_connection()

    try:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM archived_pages WHERE id = ?", (id,))

        page_tuple = cursor.fetchone()
        if page_tuple is None:
            return None

        cursor.execute(
            """
            SELECT query_id
            FROM archived_query_pages
            WHERE page_id = ?
            ORDER BY query_id
            """,
            (page_tuple["id"],),
        )

        query_ids = [query_row["query_id"] for query_row in cursor.fetchall()]
        page = Page.from_dict(
            {
                "page_id": page_tuple["id"],
                "url": page_tuple["url"],
                "query_ids": query_ids,
            }
        )

    finally:
        conn.close()

    return page
