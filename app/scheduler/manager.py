from __future__ import annotations

import os
import socket
from typing import NamedTuple
from urllib.parse import urlparse

import requests
import urllib3.util.connection as urllib3_connection
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from app.scheduler.rate_limiter import RecurringTimer

MAX_RESOURCE_BYTES = 32 * 1024 * 1024

# Arquivo's replay service is answering 503 on IPv6 and 200 on IPv4.
# Some devices like a Raspberry Pi prefer IPv6, so this ensures every
# outbound fetch stays on IPv4. GATEWAY_IPV4=0 restores both.
if os.getenv("GATEWAY_IPV4", "1").strip() != "0":
    urllib3_connection.allowed_gai_family = lambda: socket.AF_INET


class Retrieved(NamedTuple):
    body: bytes | None
    content_type: str
    url: str
    status: int | None


def create_session() -> requests.Session:
    session = requests.Session()

    # A retry has to be another queued send. urllib3 would repeat a 429
    # from inside this call and skip the provider interval.
    adapter = HTTPAdapter(max_retries=Retry(total=False))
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


def fetch_items(url: str, query_params: dict) -> dict | list | None:
    return _limiter_for(url).submit(
        _fetch_items, url, query_params, timeout=_http_budget()
    )


def fetch_bytes(
    url: str,
    method: str = "GET",
    data: bytes | None = None,
    request_content_type: str = "",
) -> Retrieved:
    loaded = _limiter_for(url).submit(
        _fetch_bytes,
        url,
        method,
        data,
        request_content_type,
        timeout=_http_budget(),
    )
    if not isinstance(loaded, Retrieved):
        return Retrieved(None, "", "", None)
    return loaded


def _interval(env_name: str) -> float:
    raw = os.getenv(env_name) or os.getenv("REQ_QUEUE_INTERVAL", "3")
    try:
        value = float(raw)
    except ValueError:
        return 3.0
    if value < 0:
        return 3.0
    return value


def _http_budget() -> float:
    try:
        connect = float(os.getenv("CONNECT_TIMEOUT", "3.05"))
        read = float(os.getenv("READ_TIMEOUT", "20"))
    except ValueError:
        connect, read = 3.05, 20.0
    return connect + read + 2


def _limiter_for(url: str) -> RecurringTimer:
    host = (urlparse(url).hostname or "").lower()
    if host == "arquivo.pt" or host.endswith(".arquivo.pt"):
        return arquivo_limiter
    if host == "archive.org" or host.endswith(".archive.org"):
        return wayback_limiter
    return default_limiter


def _fetch_items(url: str, query_params: dict) -> dict | list | None:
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

        return None


def _fetch_bytes(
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
                http_err.response.status_code if http_err.response is not None else None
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


arquivo_limiter = RecurringTimer("arquivo", _interval("ARQUIVO_QUEUE_INTERVAL"))
wayback_limiter = RecurringTimer("wayback", _interval("WAYBACK_QUEUE_INTERVAL"))
default_limiter = RecurringTimer("other", _interval("REQ_QUEUE_INTERVAL"))
arquivo_limiter.start()
wayback_limiter.start()
default_limiter.start()
