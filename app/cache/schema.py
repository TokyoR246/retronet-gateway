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

CREATE TABLE IF NOT EXISTS archived_pages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    url TEXT NOT NULL UNIQUE
);
"""
