from __future__ import annotations

import hashlib
import os
import tempfile
from pathlib import Path
from urllib.parse import urlparse

from app.archives.wayback import (
    ERA_END,
    WaybackArchiveProvider,
    WaybackUnavailable,
    archival_url,
    capture_in_era,
    capture_source,
    is_wayback_url,
)
from app.cache.database import (
    get_data_dir,
    get_resource_by_url,
    has_miss,
    save_miss,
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
from app.scheduler.manager import Retrieved, fetch_bytes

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
    fetch_url = archival_url(canon)
    cache_key = _cache_key(fetch_url, verb, payload)
    cached = _read_cached(cache_key)
    if cached is not None:
        print(
            f"Cached {('form submission' if verb == 'POST' else 'resource')}: {canon}"
        )
        return _for_browser(*cached)

    if has_miss(cache_key):
        print(f"Cached miss: {canon}")
        return None

    label = "form submission" if verb == "POST" else "resource"
    where = canon if fetch_url == canon else f"{canon} from the 1999 archive"
    print(f"Fetching {label}: {where}")
    request_type = _outbound_content_type(submission_type) if verb == "POST" else ""
    fetched = fetch_bytes(fetch_url, verb, payload, request_type)
    if not _usable(fetched) and fetch_url != canon:
        fetched = _fetch_era_capture(
            cache_key, canon, verb, payload, request_type
        )
        if fetched is None:
            return None
    elif not _usable(fetched):
        try:
            recovered = _from_wayback(fetch_url, verb, fetched.status)
        except WaybackUnavailable as err:
            print(err)
            return None
        if recovered is None:
            if fetched.status in {404, 410}:
                save_miss(cache_key)
                print(f"Remembering miss: {canon}")
            return None
        fetched = recovered

    return _store_fetched(cache_key, canon, fetched)


def _usable(fetched: Retrieved) -> bool:
    return fetched.body is not None and capture_in_era(fetched.url)


def _fetch_era_capture(
    cache_key: str,
    original_url: str,
    method: str,
    payload: bytes | None,
    request_type: str,
) -> Retrieved | None:
    """Latest pre-2000 capture when the direct Wayback URL missed the era."""
    try:
        raw = WaybackArchiveProvider().raw_url_before(original_url, ERA_END)
    except WaybackUnavailable as err:
        print(err)
        return None

    if raw is None:
        save_miss(cache_key)
        print(f"Remembering miss: {original_url}")
        return None

    print(f"Fetching era capture: {raw}")
    fetched = fetch_bytes(raw, method, payload, request_type)
    if _usable(fetched):
        return fetched
    if fetched.body is None and fetched.status not in {404, 410}:
        return None

    save_miss(cache_key)
    print(f"Remembering miss: {original_url}")
    return None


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


def _from_wayback(url: str, method: str, status: int | None) -> Retrieved | None:
    if method != "GET" or status not in {404, 410}:
        return None
    if is_wayback_url(url):
        return None

    source = capture_source(url)
    if source is None:
        return None

    when, original = source
    print(f"Asking Wayback Machine about {original}")
    raw_url = WaybackArchiveProvider().nearest_raw_url(original, when)
    if raw_url is None:
        print("No Wayback capture inside the timestamp window")
        return None

    print(f"Fetching Wayback capture: {raw_url}")
    recovered = fetch_bytes(raw_url)
    if recovered.body is None:
        if recovered.status in {404, 410}:
            return None
        raise WaybackUnavailable("Wayback Machine capture could not be retrieved")

    base_url = _replay_base(recovered.url, raw_url)
    return recovered._replace(url=base_url)


def _replay_base(final_url: str, requested_url: str) -> str:
    final = canonical_url(final_url)
    if final is not None and capture_source(final) is not None:
        return final
    return requested_url


def _store_fetched(
    cache_key: str, requested_url: str, fetched: Retrieved
) -> tuple[bytes, str]:
    body = fetched.body or b""
    source_url = canonical_url(fetched.url) or requested_url
    content_type = _content_type(fetched.content_type, source_url, body)
    is_html = _media_type(content_type) in _HTML_TYPES
    is_css = _is_css(content_type, source_url)
    if is_css and _media_type(content_type) != "text/css":
        content_type = _as_css_type(content_type)

    try:
        if is_html:
            body = rewrite_html_bytes(body, source_url)
        elif is_css:
            body = rewrite_css_bytes(body, source_url)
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
