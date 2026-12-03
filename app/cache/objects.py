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
    resource_id: int | None = None

    @classmethod
    def from_dict(cls, data: dict) -> "Page":
        return cls(
            page_id=data["page_id"],
            url=data["url"],
            resource_id=data.get("resource_id"),
        )

    def to_dict(self) -> dict:
        return {
            "page_id": self.page_id,
            "url": self.url,
            "resource_id": self.resource_id,
        }


@dataclass
class Resource:
    resource_id: int | None
    url: str
    content_type: str
    sha256: str
    size: int
    path: str
    fetched_at: datetime

    @classmethod
    def from_dict(cls, data: dict) -> "Resource":
        fetched_at = data["fetched_at"]
        if isinstance(fetched_at, str):
            fetched_at = datetime.fromisoformat(fetched_at)

        return cls(
            resource_id=data.get("resource_id"),
            url=data["url"],
            content_type=data["content_type"],
            sha256=data["sha256"],
            size=data["size"],
            path=data["path"],
            fetched_at=fetched_at,
        )

    def to_dict(self) -> dict:
        return {
            "resource_id": self.resource_id,
            "url": self.url,
            "content_type": self.content_type,
            "sha256": self.sha256,
            "size": self.size,
            "path": self.path,
            "fetched_at": self.fetched_at,
        }
