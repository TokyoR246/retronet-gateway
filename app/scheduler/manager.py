import os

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
