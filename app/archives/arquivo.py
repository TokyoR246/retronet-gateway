from app.archives.base import ArchiveProvider
from app.archives.capture import Capture, CaptureData
from app.scheduler.manager import fetch_items


class ArquivoArchiveProvider(ArchiveProvider):
    def get_captures(self, url: str, query_params: dict) -> list[Capture]:
        fetched_items = fetch_items(url, query_params)
        captures_list = []
        
        for capture_json in fetched_items.get("response_items", []):
            capture = Capture.from_dict(capture_json)
            captures_list.append(capture)

        return captures_list
        
    def get_capture_data(self, capture: Capture) -> CaptureData:
        return super().get_capture_data(capture)