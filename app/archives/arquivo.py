from __future__ import annotations

from app.archives.base import ArchiveProvider
from app.cache.objects import Capture
from app.scheduler.manager import fetch_items


class ArquivoArchiveProvider(ArchiveProvider):
    def get_captures(self, url: str, query_params: dict) -> list[Capture] | None:
        fetched_items = fetch_items(url, query_params)
        if not isinstance(fetched_items, dict):
            return None

        captures_list = []
        for capture_json in fetched_items.get("response_items", []):
            capture = Capture.from_provider(capture_json)
            captures_list.append(capture)

        return captures_list
