from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime


@dataclass
class Capture:
    capture_id: int | None
    query_id: int | None
    title: str
    url: str
    timestamp: datetime
    snippet: str

    @classmethod
    def from_dict(cls, data: dict) -> "Capture":
        timestamp = data["timestamp"]
        if isinstance(timestamp, str):
            timestamp = datetime.fromisoformat(timestamp)

        return cls(
            capture_id=data.get("capture_id"),
            query_id=data.get("query_id"),
            title=data["title"],
            url=data["url"],
            timestamp=timestamp,
            snippet=data["snippet"],
        )

    @classmethod
    def from_provider(cls, data: dict) -> "Capture":
        return cls(
            capture_id=None,
            query_id=None,
            title=data["title"],
            url=data["linkToNoFrame"],
            timestamp=datetime.strptime(data["tstamp"], "%Y%m%d%H%M%S"),
            snippet=data["snippet"],
        )

    def to_dict(self) -> dict:
        return {
            "capture_id": self.capture_id,
            "query_id": self.query_id,
            "title": self.title,
            "url": self.url,
            "timestamp": self.timestamp,
            "snippet": self.snippet,
        }


@dataclass
class Query:
    query_id: int
    query: str
    captures: list[Capture]

    @classmethod
    def from_dict(cls, data: dict) -> "Query":
        return cls(
            query_id=data["query_id"],
            query=data["query"],
            captures=data["captures"],
        )

    def to_dict(self) -> dict:
        return {
            "query_id": self.query_id,
            "query": self.query,
            "captures": [capture.to_dict() for capture in self.captures],
        }


@dataclass
class Page:
    page_id: int
    url: str

    @classmethod
    def from_dict(cls, data: dict) -> "Page":
        return cls(
            page_id=data["page_id"],
            url=data["url"],
        )

    def to_dict(self) -> dict:
        return {
            "page_id": self.page_id,
            "url": self.url,
        }
