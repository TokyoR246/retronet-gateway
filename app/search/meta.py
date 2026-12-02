from dataclasses import dataclass
from urllib.parse import quote


@dataclass
class QueryMetadata:
    query: str
    query_urlencoded: str
    total_results: int
    elapsed: str

    @classmethod
    def from_dict(cls, data: dict) -> "QueryMetadata":
        return cls(
            query=data["query"],
            query_urlencoded=quote(data["query"]),
            total_results=data["total_results"],
            elapsed=f"{data['elapsed']:,.2f}",
        )

    def to_dict(self) -> dict:
        return {
            "query": self.query,
            "query_urlencoded": self.query_urlencoded,
            "total_results": self.total_results,
            "elapsed": self.elapsed,
        }


@dataclass
class RealtimeMetadata:
    results_offset: int
    results_on_page: int
    next_page: int

    @classmethod
    def from_dict(cls, data: dict) -> "RealtimeMetadata":
        return cls(
            results_offset=data["results_offset"],
            results_on_page=data["results_on_page"],
            next_page=data["next_page"],
        )

    def to_dict(self) -> dict:
        return {
            "results_offset": self.results_offset,
            "results_on_page": self.results_on_page,
            "next_page": self.next_page,
        }
