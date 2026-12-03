from __future__ import annotations

import html
import re
from urllib.parse import quote, urljoin, urlparse, urlunparse

_UNTOUCHED_PREFIXES = (
    "#",
    "/replay?",
    "data:",
    "javascript:",
    "mailto:",
    "about:",
    "blob:",
    "vbscript:",
    "file:",
    "tel:",
)

_ATTR_RE = re.compile(
    r"(?i)(?P<attr>\b(?:href|src|lowsrc|poster|background|action|srcset|archive|data|style|content)\s*=\s*)"
    r'(?:"(?P<double>[^"]*)"|\'(?P<single>[^\']*)\'|(?P<bare>[^\s<>"\']+))'
)

_TAG_BEFORE_RE = re.compile(r"(?i)<([a-zA-Z][\w:-]*)\b[^<]*$")

_BLOCK_RE = re.compile(
    r"(?is)"
    r"(?P<style><style\b[^>]*>)(?P<style_body>.*?)(?P<style_end></style\s*>)"
    r"|(?P<script><script\b[^>]*>)(?P<script_body>.*?)(?P<script_end></script\s*>)"
)

_BASE_RE = re.compile(
    r"(?i)<base\b[^>]*\bhref\s*=\s*"
    r'(?:"(?P<double>[^"]*)"|\'(?P<single>[^\']*)\'|(?P<bare>[^\s<>"\']+))'
)

_CSS_URL_RE = re.compile(
    r"""(?is)url\(\s*(?P<q>["']?)(?P<url>.*?)(?P=q)\s*\)"""
)

_CSS_IMPORT_RE = re.compile(
    r"""(?is)@import\s+(?P<q>["'])(?P<url>.*?)(?P=q)"""
)

_REFRESH_RE = re.compile(
    r"(?i)(^.*?\burl\s*=\s*)(?P<q>[\"']?)(?P<url>.+?)(?P=q)\s*$"
)

# Replay URLs embed the original URL, so "http://" sits inside the path.
# urllib.parse.urljoin drops that empty segment when it resolves a relative
# path. Resolve against the embedded URL and keep the replay prefix.
_EMBEDDED_URL_RE = re.compile(r"https?://", re.IGNORECASE)

# Arquivo adds this so a modern browser stays inside its replay frame.
# Netscape 4 and IE 4 treat an unknown target as a new window.
_WB_TARGET_RE = re.compile(
    r"""(?i)\s+target\s*=\s*(?:(?P<q>["'])___wb_replay_top_frame(?P=q)|___wb_replay_top_frame)(?=[\s>/])"""
)

# A base href of https://arquivo.pt makes the browser resolve /replay?url=
# against Arquivo instead of the gateway.
_BASE_TAG_RE = re.compile(r"(?i)<base\b[^>]*>")

# Arquivo's pywb replay inserts this block, including wombat.js.
# Netscape 4 and IE 4 fail those scripts and pop an error dialog.
_WB_INSERT_RE = re.compile(
    r"(?is)<!--\s*WB Insert\s*-->.*?<!--\s*End WB Insert\s*-->"
)
_WOMBAT_SCRIPT_RE = re.compile(
    r"""(?is)<script\b[^>]*\bsrc\s*=\s*(?:"[^"]*wombat\.js[^"]*"|'[^']*wombat\.js[^']*'|[^\s>]*wombat\.js[^\s>]*)[^>]*>\s*</script>"""
)
_WBINFO_SCRIPT_RE = re.compile(
    r"(?is)<script\b[^>]*>(?:(?!</script>).)*(?:_WBWombatInit|wbinfo\.wombat_ts|wbinfo\.prefix)(?:(?!</script>).)*</script>"
)
_ARCHIVE_FOOTER_RE = re.compile(
    r"(?is)(</html\s*>)\s*<hr\s*>\s*<h6\b[^>]*>\s*Internet URL-.*?</h6>"
)


def resolve_url(base_url: str, ref: str) -> str:
    value = ref.strip()
    if not value:
        return base_url

    parsed = urlparse(value)
    embedded = _split_embedded_archive_url(base_url)

    if value.startswith("//"):
        if embedded is None:
            return urljoin(base_url, value)
        prefix, original = embedded
        scheme = urlparse(original).scheme or "http"
        return prefix + scheme + ":" + value

    if parsed.scheme in {"http", "https"}:
        absolute = urljoin(base_url, value)
        if embedded is None or _is_already_archived(absolute, base_url):
            return absolute
        prefix, _original = embedded
        return prefix + absolute

    if value.startswith("/") and _is_archive_path(value):
        return urljoin(base_url, value)

    if embedded is not None:
        prefix, original = embedded
        return prefix + urljoin(original, value)

    return urljoin(base_url, value)


def _is_already_archived(url: str, base_url: str) -> bool:
    if urlparse(url).netloc == urlparse(base_url).netloc:
        return True
    return _split_embedded_archive_url(url) is not None


def _is_archive_path(url: str) -> bool:
    path = urlparse(url).path
    if _EMBEDDED_URL_RE.search(path):
        return True
    lowered = path.lower()
    if lowered.startswith(("/wayback/", "/noframe/")):
        return True
    return re.match(r"/web/\d{4,}", lowered) is not None


def _split_embedded_archive_url(url: str) -> tuple[str, str] | None:
    parsed = urlparse(url)
    match = _EMBEDDED_URL_RE.search(parsed.path)
    if match is None:
        return None

    prefix = f"{parsed.scheme}://{parsed.netloc}{parsed.path[: match.start()]}"
    original = parsed.path[match.start() :]
    if parsed.query:
        original = f"{original}?{parsed.query}"
    return prefix, original


def canonical_url(url: str) -> str | None:
    if not isinstance(url, str):
        return None

    candidate = url.strip()
    if not candidate or any(char.isspace() for char in candidate):
        return None

    parsed = urlparse(candidate)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        return None

    return urlunparse(parsed._replace(fragment=""))


def append_query(url: str, query: str) -> str:
    if not query:
        return url

    parsed = urlparse(url)
    merged = f"{parsed.query}&{query}" if parsed.query else query
    return urlunparse(parsed._replace(query=merged))


def replay_url(url: str) -> str | None:
    canon = canonical_url(url)
    if canon is None:
        return None
    return "/replay?url=" + quote(canon, safe="")


def rewrite_url(raw: str, base_url: str) -> str:
    value = raw.strip()
    if not value:
        return raw

    lowered = value.lower()
    if lowered.startswith(_UNTOUCHED_PREFIXES):
        return raw

    absolute = resolve_url(base_url, value)
    canon = canonical_url(absolute)
    if canon is None:
        return raw

    rewritten = "/replay?url=" + quote(canon, safe="")
    fragment = urlparse(absolute).fragment
    if fragment:
        rewritten += "#" + quote(fragment, safe="")
    return rewritten


def rewrite_css(text: str, base_url: str) -> str:
    def replace_import(match: re.Match) -> str:
        quote_char = match.group("q")
        url = rewrite_url(match.group("url").strip(), base_url)
        return f"@import {quote_char}{url}{quote_char}"

    def replace_url(match: re.Match) -> str:
        quote_char = match.group("q")
        url = rewrite_url(match.group("url").strip(), base_url)
        return f"url({quote_char}{url}{quote_char})"

    rewritten = _CSS_IMPORT_RE.sub(replace_import, text)
    return _CSS_URL_RE.sub(replace_url, rewritten)


def rewrite_html(text: str, page_url: str) -> str:
    base_url = _document_base(text, page_url)
    pieces = []
    cursor = 0

    for match in _BLOCK_RE.finditer(text):
        pieces.append(_rewrite_html_fragment(text[cursor : match.start()], base_url))
        if match.group("style") is not None:
            pieces.append(_rewrite_html_fragment(match.group("style"), base_url))
            pieces.append(_rewrite_style_body(match.group("style_body"), base_url))
            pieces.append(match.group("style_end"))
        else:
            pieces.append(_rewrite_html_fragment(match.group("script"), base_url))
            pieces.append(match.group("script_body"))
            pieces.append(match.group("script_end"))
        cursor = match.end()

    pieces.append(_rewrite_html_fragment(text[cursor:], base_url))
    rewritten = _WB_TARGET_RE.sub("", "".join(pieces))
    rewritten = _BASE_TAG_RE.sub("", rewritten)
    return strip_archive_chrome(rewritten)


def strip_archive_chrome(text: str) -> str:
    text = _WB_INSERT_RE.sub("", text)
    text = _WOMBAT_SCRIPT_RE.sub("", text)
    text = _WBINFO_SCRIPT_RE.sub("", text)
    return _ARCHIVE_FOOTER_RE.sub(r"\1", text)


def strip_archive_chrome_bytes(body: bytes) -> bytes:
    text = body.decode("latin-1")
    stripped = strip_archive_chrome(text)
    if stripped == text:
        return body
    return stripped.encode("latin-1")


def rewrite_html_bytes(body: bytes, page_url: str) -> bytes:
    text = body.decode("latin-1")
    try:
        return rewrite_html(text, page_url).encode("latin-1")
    except UnicodeEncodeError as err:
        print(f"Could not rewrite HTML: {err}")
        return body


def rewrite_css_bytes(body: bytes, page_url: str) -> bytes:
    text = body.decode("latin-1")
    rewritten = rewrite_css(text, page_url)
    if rewritten == text:
        return body
    try:
        return rewritten.encode("latin-1")
    except UnicodeEncodeError as err:
        print(f"Could not rewrite CSS: {err}")
        return body


def _document_base(text: str, page_url: str) -> str:
    match = _BASE_RE.search(text)
    if match is None:
        return page_url

    raw = _match_value(match)
    if raw is None:
        return page_url

    joined = resolve_url(page_url, html.unescape(raw).strip())
    return canonical_url(joined) or page_url


def _rewrite_style_body(body: str, base_url: str) -> str:
    unescaped = html.unescape(body)
    rewritten = rewrite_css(unescaped, base_url)
    if rewritten == unescaped:
        return body
    return rewritten.replace("&", "&amp;")


def _rewrite_html_fragment(fragment: str, base_url: str) -> str:
    def replace(match: re.Match) -> str:
        return _replace_attribute(fragment, match, base_url)

    return _ATTR_RE.sub(replace, fragment)


def _replace_attribute(fragment: str, match: re.Match, base_url: str) -> str:
    raw_value = _match_value(match)
    if raw_value is None:
        return match.group(0)

    attr_name = match.group("attr").split("=")[0].strip().lower()
    tag = _tag_before(fragment, match.start())
    if tag == "base" and attr_name == "href":
        return match.group(0)
    if attr_name == "data" and tag not in {"object", "embed"}:
        return match.group(0)

    value = html.unescape(raw_value)
    if attr_name == "content":
        new_value = _rewrite_refresh(value, base_url)
    elif attr_name == "style":
        new_value = rewrite_css(value, base_url)
    elif attr_name in {"srcset", "archive"}:
        new_value = _rewrite_list(value, base_url)
    else:
        new_value = rewrite_url(value, base_url)

    if new_value == value:
        return match.group(0)

    quote_char = _match_quote(match)
    escaped = _escape_attr(new_value, quote_char)
    if quote_char is None:
        return f"{match.group('attr')}{escaped}"
    return f"{match.group('attr')}{quote_char}{escaped}{quote_char}"


def _rewrite_refresh(value: str, base_url: str) -> str:
    match = _REFRESH_RE.match(value.strip())
    if match is None:
        return value

    quote_char = match.group("q")
    url = rewrite_url(match.group("url").strip(), base_url)
    return f"{match.group(1)}{quote_char}{url}{quote_char}"


def _rewrite_list(value: str, base_url: str) -> str:
    candidates = []
    for part in value.split(","):
        item = part.strip()
        if not item:
            continue
        pieces = item.split(None, 1)
        rewritten = rewrite_url(pieces[0], base_url)
        if len(pieces) == 1:
            candidates.append(rewritten)
        else:
            candidates.append(f"{rewritten} {pieces[1]}")
    return ", ".join(candidates)


def _tag_before(fragment: str, index: int) -> str:
    match = _TAG_BEFORE_RE.search(fragment[:index])
    if match is None:
        return ""
    return match.group(1).lower()


def _match_value(match: re.Match) -> str | None:
    if match.group("double") is not None:
        return match.group("double")
    if match.group("single") is not None:
        return match.group("single")
    return match.group("bare")


def _match_quote(match: re.Match) -> str | None:
    if match.group("double") is not None:
        return '"'
    if match.group("single") is not None:
        return "'"
    return None


def _escape_attr(value: str, quote_char: str | None) -> str:
    escaped = value.replace("&", "&amp;")
    if quote_char == '"':
        return escaped.replace('"', "&quot;")
    if quote_char == "'":
        return escaped.replace("'", "&#39;")
    return escaped
