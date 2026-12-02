SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS archived_queries (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    query TEXT NOT NULL UNIQUE
);

CREATE TABLE IF NOT EXISTS archived_pages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    url TEXT NOT NULL UNIQUE
);

CREATE TABLE IF NOT EXISTS archived_query_pages (
    query_id INTEGER NOT NULL,
    page_id INTEGER NOT NULL,
    PRIMARY KEY (query_id, page_id),
    FOREIGN KEY (query_id) REFERENCES archived_queries(id) ON DELETE CASCADE,
    FOREIGN KEY (page_id) REFERENCES archived_pages(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_archived_query_pages_page_id
    ON archived_query_pages (page_id);
"""
