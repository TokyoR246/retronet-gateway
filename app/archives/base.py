from abc import ABC, abstractmethod
from typing import Any

from app.archives.capture import Capture, CaptureData


class ArchiveProvider(ABC):
    # @abstractmethod
    # def get_nearest_capture(self, url: str, target_date: datetime) -> Capture:
    #     pass

    @abstractmethod
    def get_captures(self, *args: Any, **kwargs: Any) -> list[Capture]:
        pass

    @abstractmethod
    def get_capture_data(self, capture: Capture) -> CaptureData:
        pass