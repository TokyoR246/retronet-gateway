SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS archived_queries (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    query TEXT NOT NULL UNIQUE
);

CREATE TABLE IF NOT EXISTS archived_captures (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    query_id INTEGER NOT NULL,
    title TEXT NOT NULL,
    url TEXT NOT NULL,
    timestamp TEXT NOT NULL,
    snippet TEXT NOT NULL,
    UNIQUE (query_id, url),
    FOREIGN KEY (query_id) REFERENCES archived_queries(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_archived_captures_url
    ON archived_captures (url);

CREATE TABLE IF NOT EXISTS archived_resources (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    url TEXT NOT NULL UNIQUE,
    content_type TEXT NOT NULL,
    sha256 TEXT NOT NULL,
    size INTEGER NOT NULL,
    path TEXT NOT NULL,
    fetched_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS archived_pages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    url TEXT NOT NULL UNIQUE,
    resource_id INTEGER,
    FOREIGN KEY (resource_id) REFERENCES archived_resources (id)
);

CREATE TABLE IF NOT EXISTS archived_misses (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    url TEXT NOT NULL UNIQUE,
    checked_at TEXT NOT NULL
);
"""
