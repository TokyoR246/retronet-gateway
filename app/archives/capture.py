from dataclasses import dataclass
from datetime import datetime


@dataclass
class Capture:
    title: str
    url: str
    timestamp: datetime
    snippet: str

    @classmethod
    def from_dict(cls, data: dict) -> "Capture":
        return cls(
            title=data["title"],
            url=data["linkToOriginalFile"],
            timestamp=datetime.strptime(data["tstamp"], "%Y%m%d%H%M%S"),
            snippet=data["snippet"]
        )

    def to_dict(self) -> dict:
        return {
            "title": self.title,
            "url": self.url,
            "timestamp": self.timestamp,
            "snippet": self.snippet
        }

class CaptureData:
    pass