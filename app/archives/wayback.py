from __future__ import annotations

import os
import re
from datetime import datetime, timedelta
from urllib.parse import urlparse, urlunparse

from app.scheduler.manager import fetch_items

CDX_URL = "https://web.archive.org/cdx/search/cdx"
_DEFAULT_WINDOW_DAYS = 90

# A replay path ends in /<14 digit timestamp><optional modifier>/<original url>.
# Modifiers look like id_ and im_.
_CAPTURE_RE = re.compile(
    r"(?i)/(?P<timestamp>\d{14})(?:[a-z]{2}_)?/(?P<original>https?://.*)$"
)


class WaybackUnavailable(Exception):
    pass


def capture_source(url: str) -> tuple[datetime, str] | None:
    parsed = urlparse(url)
    match = _CAPTURE_RE.search(parsed.path)
    if match is None:
        return None

    try:
        when = datetime.strptime(match.group("timestamp"), "%Y%m%d%H%M%S")
    except ValueError:
        return None

    original = match.group("original")
    if parsed.query:
        original = f"{original}?{parsed.query}"
    return when, original


def is_wayback_url(url: str) -> bool:
    host = (urlparse(url).hostname or "").lower()
    return host == "archive.org" or host.endswith(".archive.org")


class WaybackArchiveProvider:
    def nearest_raw_url(self, original_url: str, when: datetime) -> str | None:
        days = _window_days()
        start = when - timedelta(days=days)
        end = when + timedelta(days=days)
        rows = fetch_items(
            CDX_URL,
            {
                "url": _lookup_url(original_url),
                "from": _stamp(start),
                "to": _stamp(end),
                "output": "json",
                "fl": "timestamp,original,statuscode",
                "filter": "statuscode:200",
                "matchType": "exact",
                "closest": _stamp(when),
                "sort": "closest",
                "limit": "1",
            },
        )
        if not isinstance(rows, list):
            raise WaybackUnavailable("Wayback Machine lookup failed")

        for row in rows:
            if not isinstance(row, list) or len(row) < 3:
                continue
            timestamp, original, status = row[0], row[1], row[2]
            if timestamp == "timestamp" or status != "200":
                continue
            if not isinstance(timestamp, str) or not isinstance(original, str):
                continue
            return f"https://web.archive.org/web/{timestamp}id_/{original}"

        return None


def _window_days() -> int:
    raw = os.getenv("WAYBACK_WINDOW_DAYS", str(_DEFAULT_WINDOW_DAYS))
    try:
        days = int(raw)
    except ValueError:
        return _DEFAULT_WINDOW_DAYS
    if days < 0:
        return _DEFAULT_WINDOW_DAYS
    return days


def _stamp(value: datetime) -> str:
    return value.strftime("%Y%m%d%H%M%S")


def _lookup_url(url: str) -> str:
    parsed = urlparse(url)
    hostname = parsed.hostname
    if not hostname:
        return url

    port = parsed.port
    scheme = parsed.scheme.lower()
    drop_port = (
        port is None
        or (scheme == "http" and port == 80)
        or (scheme == "https" and port == 443)
    )
    netloc = hostname if drop_port else f"{hostname}:{port}"
    path = parsed.path or "/"
    return urlunparse((scheme, netloc, path, "", parsed.query, ""))
