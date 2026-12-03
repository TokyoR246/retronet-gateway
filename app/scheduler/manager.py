from __future__ import annotations

import os
from typing import NamedTuple

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry


def create_session() -> requests.Session:
    session = requests.Session()

    retry_strategy = Retry(
        total=3, backoff_factor=3, status_forcelist=[429, 500, 502, 503, 504]
    )
    adapter = HTTPAdapter(max_retries=retry_strategy)
    session.mount("https://", adapter)
    session.mount("http://", adapter)

    # api_key = os.getenv("API_KEY", "")
    session.headers.update(
        {
            "Accept": "application/json",
            "User-Agent": "RetroNetGateway/1.0 (vintage browser gateway)",
        }
    )

    return session


def fetch_items(url: str, query_params: dict) -> dict:
    with create_session() as session:
        try:
            response = session.get(
                url,
                params=query_params,
                timeout=(
                    float(os.getenv("CONNECT_TIMEOUT", "3.05")),
                    float(os.getenv("READ_TIMEOUT", "20")),
                ),
            )
            response.raise_for_status()
            return response.json()

        except requests.exceptions.HTTPError as http_err:
            print(f"HTTP error occurred: {http_err} (Status: {response.status_code})")
        except requests.exceptions.Timeout:
            print("The request timed out.")
        except requests.exceptions.RequestException as err:
            print(f"Network or connection error: {err}")

        return {}


MAX_RESOURCE_BYTES = 32 * 1024 * 1024


class Retrieved(NamedTuple):
    body: bytes | None
    content_type: str
    url: str
    status: int | None


def fetch_bytes(
    url: str,
    method: str = "GET",
    data: bytes | None = None,
    request_content_type: str = "",
) -> Retrieved:
    headers = {"Accept": "*/*"}
    if request_content_type:
        headers["Content-Type"] = request_content_type

    with create_session() as session:
        try:
            with session.request(
                method,
                url,
                data=data,
                headers=headers,
                timeout=(
                    float(os.getenv("CONNECT_TIMEOUT", "3.05")),
                    float(os.getenv("READ_TIMEOUT", "20")),
                ),
                stream=True,
            ) as response:
                response.raise_for_status()
                content_type = response.headers.get("Content-Type", "")
                body = _read_body(response)
                return Retrieved(body, content_type, response.url, response.status_code)

        except requests.exceptions.HTTPError as http_err:
            status = (
                http_err.response.status_code
                if http_err.response is not None
                else None
            )
            final_url = http_err.response.url if http_err.response is not None else ""
            print(f"HTTP error occurred: {http_err} (Status: {status})")
            return Retrieved(None, "", final_url, status)
        except requests.exceptions.Timeout:
            print("The request timed out.")
        except requests.exceptions.RequestException as err:
            print(f"Network or connection error: {err}")

        return Retrieved(None, "", "", None)


def _read_body(response: requests.Response) -> bytes | None:
    chunks = []
    size = 0

    for chunk in response.iter_content(chunk_size=64 * 1024):
        if not chunk:
            continue
        size += len(chunk)
        if size > MAX_RESOURCE_BYTES:
            print("The resource exceeded the size limit.")
            return None
        chunks.append(chunk)

    return b"".join(chunks)
