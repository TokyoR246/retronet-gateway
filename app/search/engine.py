# In the future, order the results by relevance, quality,
# freshness, and context like location, similar to Google.
# For now, just report what gets returned by the provider's API.

import io
import os
import re
import time
from collections.abc import Callable
from pathlib import Path
from typing import TypeVar
from urllib.parse import urlparse

from typing_extensions import ParamSpec

from app.archives.arquivo import ArquivoArchiveProvider
from app.cache.database import get_query_by_query, save_query_results
from app.cache.objects import Capture
from app.renderer.rewrite import replay_url
from app.search.meta import QueryMetadata, RealtimeMetadata

TEMPLATES = Path(__file__).resolve().parent / "templates"
P = ParamSpec("P")
R = TypeVar("R")


def _format(template: str, **kwargs) -> str:
    def replace_match(match):
        key = match.group(1)
        return str(kwargs[key]) if key in kwargs else match.group(0)

    return re.sub(r"\$([a-zA-Z0-9_]+)\$", replace_match, template)


def _substitute_values(buffer: io.StringIO, substitutions: dict) -> io.StringIO:
    substituted = _format(buffer.getvalue(), **substitutions)

    file_stream = io.StringIO()
    file_stream.write(substituted)
    file_stream.seek(0)
    return file_stream


def _get_file_as_buffer(file_path: Path):
    return io.StringIO(file_path.read_text(encoding="utf-8"))


def _get_elapsed(
    func: Callable[P, R], *args: P.args, **kwargs: P.kwargs
) -> tuple[float, R]:
    start = time.perf_counter()
    return_data = func(*args, **kwargs)
    elapsed = time.perf_counter() - start
    return elapsed, return_data


def _split_into_thirds_by_word(text: str) -> str:
    n = len(text)
    if n < 3:
        return text

    first_break = text.find(" ", n // 3)
    second_break = text.find(" ", (2 * n) // 3)

    if first_break == -1 or second_break == -1 or first_break == second_break:
        third = n // 3
        return f"{text[:third]}\n{text[third : 2 * third]}\n{text[2 * third :]}"

    return (
        f"{text[:first_break]}<br>"
        f"{text[first_break + 1 : second_break]}<br>"
        f"{text[second_break + 1 :]}"
    )


def _format_snippet(snippet: str) -> str:
    snippet = _split_into_thirds_by_word(snippet)
    snippet = snippet.replace("<em>", "<b>")
    snippet = snippet.replace("</em>", "</b>")
    return snippet


def _is_url(text: str) -> bool:
    if not isinstance(text, str):
        return False

    text = text.strip()
    if " " in text:
        return False

    if not text.startswith(("http://", "https://")):
        text = "https://" + text

    try:
        result = urlparse(text)
        has_domain = "." in result.netloc and not result.netloc.startswith(".")
        return result.scheme in ("http", "https") and has_domain
    except ValueError:
        return False


def _url_to_words(url: str) -> str:
    if not isinstance(url, str):
        return ""

    cleaned = re.sub(r"^(https?:)?//", "", url.strip(), flags=re.IGNORECASE)
    cleaned = re.sub(r"[^a-zA-Z0-9]+", " ", cleaned)
    return cleaned.strip()


class SearchEngine:
    def perform_query(self, query: str) -> tuple[QueryMetadata, list[Capture]]:
        query = query.strip().lower()

        if _is_url(query):
            query = _url_to_words(query)

        elapsed, existing_query = _get_elapsed(get_query_by_query, query)
        if existing_query is not None:
            print("An existing matching query was found")
            captures = existing_query.captures
        else:
            print(
                "No existing matching query was found. "
                "Sending request to archive provider..."
            )

            arquivo = ArquivoArchiveProvider()

            elapsed, captures = _get_elapsed(
                arquivo.get_captures,
                "https://arquivo.pt/textsearch",
                {
                    "q": query,
                    "offset": 0,
                    "maxItems": 100,
                    "dedupField": "url",
                    "dedupValue": 1,
                    "to": 1999,
                    "timeline": "false",
                    "language": "en",
                },
            )

            if captures is None:
                print("The archive request failed. Results were not saved.")
                captures = []
            else:
                for capture in captures:
                    capture.snippet = _format_snippet(capture.snippet)

                captures = save_query_results(query, captures).captures

        query_metadata = QueryMetadata.from_dict(
            {
                "query": query,
                "total_results": len(captures),
                "elapsed": elapsed,
            }
        )

        return query_metadata, captures

    def paginate_results(self, captures: list[Capture]) -> list[list[Capture]]:
        results_per_page = int(os.getenv("RESULTS_PER_PAGE", "10"))
        pages = [
            captures[i : i + results_per_page]
            for i in range(0, len(captures), results_per_page)
        ]
        return pages

    def stitch_results(self, pages: list[list[Capture]]) -> list[io.StringIO]:
        page_buffers = []

        for page in pages:
            page_buffer = io.StringIO()

            for result in page:
                result_values = result.to_dict()
                result_values["replay_url"] = replay_url(result.url) or result.url
                substituted_result = _substitute_values(
                    _get_file_as_buffer(
                        TEMPLATES / "se_2000" / "components" / "search_result.html"
                    ),
                    result_values,
                )
                page_buffer.seek(0, io.SEEK_END)
                page_buffer.write(substituted_result.getvalue())

            page_buffers.append(page_buffer)

        return page_buffers

    def redraw(
        self,
        page_buffer: io.StringIO,
        query_metadata: QueryMetadata,
        realtime_metadata: RealtimeMetadata,
    ) -> io.StringIO:
        subbed_frontend = _substitute_values(
            _get_file_as_buffer(TEMPLATES / "se_2000" / "components" / "frontend.html"),
            query_metadata.to_dict(),
        )
        subbed_results = _substitute_values(
            subbed_frontend, {"search_results": page_buffer.getvalue()}
        )
        subbed_realtime_metadata = _substitute_values(
            subbed_results, realtime_metadata.to_dict()
        )
        return subbed_realtime_metadata

    def return_no_results(self, query_metadata: QueryMetadata) -> io.StringIO:
        subbed_frontend = _substitute_values(
            _get_file_as_buffer(
                TEMPLATES / "se_2000" / "components" / "no_results.html"
            ),
            query_metadata.to_dict(),
        )
        return subbed_frontend

    def return_landing_page(self) -> io.StringIO:
        return _get_file_as_buffer(
            TEMPLATES / "se_2000" / "components" / "landing.html"
        )
