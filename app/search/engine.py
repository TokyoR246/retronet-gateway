# In the future, order the results by relevance, quality,
# freshness, and context like location, similar to Google.
# For now, just report what gets returned by the provider's API.

import io
import os
import re
from pathlib import Path

from app.archives.arquivo import ArquivoArchiveProvider
from app.archives.capture import Capture

TEMPLATES = Path(__file__).resolve().parent / "templates"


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


class SearchEngine:
    def perform_query(self, query: str) -> list[Capture]:
        arquivo = ArquivoArchiveProvider()
        return arquivo.get_captures(
            "https://arquivo.pt/textsearch",
            {
                "q": f"{query}",
                "offset": 0,
                "maxItems": 60,
                "dedupField": "url",
                "dedupValue": 1,
                "to": 1999,
                "timeline": "false",
                "language": "en",
            },
        )

    def paginate_results(self, captures: list[Capture]) -> list[list[Capture]]:
        results_per_page = int(os.getenv("RESULTS_PER_PAGE", "10"))
        pages = [
            captures[i : i + results_per_page]
            for i in range(0, len(captures), results_per_page)
        ]
        return pages

    def stitch_results(self, results: list[list[Capture]]) -> list[io.StringIO]:
        buffers = []

        for page in results:
            buffer = io.StringIO()

            for result in page:
                substituted_result = _substitute_values(
                    _get_file_as_buffer(
                        TEMPLATES / "se_2000" / "components" / "search_result.html"
                    ),
                    result.to_dict(),
                )
                buffer.seek(0, io.SEEK_END)
                buffer.write(substituted_result.getvalue())

            buffers.append(buffer)

        return buffers

    def substitute_frontend(self, search_metadata: dict) -> io.StringIO:
        return _substitute_values(
            _get_file_as_buffer(TEMPLATES / "se_2000" / "components" / "frontend.html"),
            search_metadata,
        )

    def substitute_results(
        self, frontend: io.StringIO, results: io.StringIO
    ) -> io.StringIO:
        return _substitute_values(frontend, {"search_results": results.getvalue()})
