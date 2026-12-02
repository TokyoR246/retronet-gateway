from dataclasses import dataclass


@dataclass
class Query:
    query_id: int
    query: str
    urls: list[str]

    @classmethod
    def from_dict(cls, data: dict) -> "Query":
        return cls(
            query_id=data["query_id"],
            query=data["query"],
            urls=data["urls"],
        )

    def to_dict(self) -> dict:
        return {
            "query_id": self.query_id,
            "query": self.query,
            "urls": self.urls,
        }


@dataclass
class Page:
    page_id: int
    url: str
    query_ids: list[int]

    @classmethod
    def from_dict(cls, data: dict) -> "Page":
        return cls(
            page_id=data["page_id"],
            url=data["url"],
            query_ids=data["query_ids"],
        )

    def to_dict(self) -> dict:
        return {
            "page_id": self.page_id,
            "url": self.url,
            "query_ids": self.query_ids,
        }
