from __future__ import annotations

import hashlib
import os
import tempfile
from pathlib import Path
from urllib.parse import urlparse

from app.cache.database import (
    get_data_dir,
    get_resource_by_url,
    save_page,
    save_resource,
)
from app.cache.objects import Resource
from app.renderer.rewrite import (
    canonical_url,
    rewrite_css_bytes,
    rewrite_html_bytes,
    strip_archive_chrome_bytes,
)
from app.scheduler.manager import fetch_bytes

_GENERIC_TYPES = {"", "application/octet-stream", "binary/octet-stream"}
_HTML_TYPES = {"text/html", "application/xhtml+xml"}

_EXTENSION_TYPES = {
    ".gif": "image/gif",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".webp": "image/webp",
    ".bmp": "image/bmp",
    ".ico": "image/x-icon",
    ".svg": "image/svg+xml",
    ".css": "text/css",
    ".js": "application/javascript",
    ".html": "text/html",
    ".htm": "text/html",
    ".txt": "text/plain",
    ".swf": "application/x-shockwave-flash",
    ".pdf": "application/pdf",
    ".mid": "audio/midi",
    ".mp3": "audio/mpeg",
    ".wav": "audio/wav",
}


def load_resource(
    url: str,
    method: str = "GET",
    submission: bytes | None = None,
    submission_type: str = "",
) -> tuple[bytes, str] | None:
    canon = canonical_url(url)
    if canon is None:
        return None

    verb = method.upper()
    if verb not in {"GET", "POST"}:
        return None

    payload = submission if verb == "POST" else None
    cache_key = _cache_key(canon, verb, payload)
    cached = _read_cached(cache_key)
    if cached is not None:
        print(f"Cached {('form submission' if verb == 'POST' else 'resource')}: {canon}")
        return _for_browser(*cached)

    print(f"Fetching {('form submission' if verb == 'POST' else 'resource')}: {canon}")
    request_type = _outbound_content_type(submission_type) if verb == "POST" else ""
    fetched = fetch_bytes(canon, verb, payload, request_type)
    if fetched is None:
        return None

    body, header, final_url = fetched
    base_url = canonical_url(final_url) or canon
    content_type = _content_type(header, canon, body)
    is_html = _media_type(content_type) in _HTML_TYPES
    is_css = _is_css(content_type, canon)
    if is_css and _media_type(content_type) != "text/css":
        content_type = _as_css_type(content_type)

    try:
        if is_html:
            body = rewrite_html_bytes(body, base_url)
        elif is_css:
            body = rewrite_css_bytes(body, base_url)
    except (UnicodeError, ValueError) as err:
        print(f"Could not rewrite resource: {err}")

    resource = store_resource(cache_key, content_type, body)
    if is_html:
        save_page(cache_key, resource.resource_id)

    return _for_browser(body, content_type)


def _for_browser(body: bytes, content_type: str) -> tuple[bytes, str]:
    if _media_type(content_type) in _HTML_TYPES:
        body = strip_archive_chrome_bytes(body)
    return body, content_type


def _cache_key(url: str, method: str, body: bytes | None) -> str:
    if method != "POST":
        return url

    digest = hashlib.sha256(body or b"").hexdigest()
    return f"{url}\nPOST\n{digest}"


def _outbound_content_type(header: str) -> str:
    return _sanitize_content_type(header) or "application/x-www-form-urlencoded"


def store_resource(url: str, content_type: str, body: bytes) -> Resource:
    digest = hashlib.sha256(body).hexdigest()
    relative = f"resources/{digest[:2]}/{digest}"
    destination = get_data_dir() / relative
    destination.parent.mkdir(parents=True, exist_ok=True)
    _write_atomic(destination, body)
    return save_resource(
        url=url,
        content_type=content_type,
        sha256=digest,
        size=len(body),
        path=relative,
    )


def _read_cached(url: str) -> tuple[bytes, str] | None:
    resource = get_resource_by_url(url)
    if resource is None:
        return None

    path = _resource_file(resource.path)
    if path is None:
        print(f"Cached resource file missing. Fetching again: {url}")
        return None

    try:
        return path.read_bytes(), resource.content_type
    except OSError as err:
        print(f"Could not read cached resource: {err}")
        return None


def _resource_file(relative: str) -> Path | None:
    root = get_data_dir().resolve()
    candidate = (root / relative).resolve()
    if candidate != root and root not in candidate.parents:
        return None
    if not candidate.is_file():
        return None
    return candidate


def _write_atomic(destination: Path, body: bytes) -> None:
    descriptor, temporary_name = tempfile.mkstemp(
        dir=destination.parent, prefix=f"{destination.name}.", suffix=".tmp"
    )
    temporary = Path(temporary_name)
    try:
        with os.fdopen(descriptor, "wb") as handle:
            handle.write(body)
        os.replace(temporary, destination)
    except Exception:
        temporary.unlink(missing_ok=True)
        raise


def _content_type(header: str, url: str, body: bytes) -> str:
    cleaned = _sanitize_content_type(header)
    media = _media_type(cleaned)
    if media not in _GENERIC_TYPES:
        return cleaned
    if _looks_like_html(body):
        return "text/html"

    guessed = _guess_from_url(url)
    return guessed or "application/octet-stream"


def _sanitize_content_type(header: str) -> str:
    cleaned = " ".join(header.replace("\r", " ").replace("\n", " ").split())
    if not cleaned or len(cleaned) > 200:
        return ""

    media = cleaned.split(";", 1)[0].strip().lower()
    if "/" not in media or " " in media:
        return ""
    return cleaned


def _media_type(content_type: str) -> str:
    return content_type.split(";", 1)[0].strip().lower()


def _is_css(content_type: str, url: str) -> bool:
    media = _media_type(content_type)
    if media == "text/css":
        return True
    if media not in _GENERIC_TYPES and media != "text/plain":
        return False
    return urlparse(url).path.lower().endswith(".css")


def _as_css_type(content_type: str) -> str:
    _, separator, rest = content_type.partition(";")
    if not separator:
        return "text/css"
    return f"text/css;{rest}"


def _looks_like_html(body: bytes) -> bool:
    sample = body.lstrip(b"\xef\xbb\xbf").lstrip()[:256].lower()
    return sample.startswith(
        (
            b"<!doctype html",
            b"<html",
            b"<head",
            b"<body",
            b"<title",
            b"<meta",
            b"<base",
        )
    )


def _guess_from_url(url: str) -> str:
    path = urlparse(url).path.lower()
    for extension, content_type in _EXTENSION_TYPES.items():
        if path.endswith(extension):
            return content_type
    return ""
