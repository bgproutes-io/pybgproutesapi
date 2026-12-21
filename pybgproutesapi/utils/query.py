from typing import Any

import requests
from bgproutes_oauth import get_session

from ..constants import API_VERSION
from .errors import BGPAPIError, handle_error_response


def _csv(val: list[Any] | str | None) -> str | None:
    """Accept list or comma-separated string and return CSV or None."""
    if val is None:
        return None
    if isinstance(val, str):
        return val
    return ",".join(map(str, val))


def _request(method, path, details, base_url, api_key, **kwargs):
    with get_session("data", base_url=base_url, api_key=api_key) as session:
        response = session.request(method, f"/{API_VERSION}{path}", **kwargs)
    try:
        content = response.json()
    except ValueError:
        raise requests.HTTPError(
            f"Invalid JSON from Data API (HTTP {response.status_code})."
        ) from None
    if not response.ok:
        handle_error_response(response, content)
    if not isinstance(content, dict) or "data" not in content:
        raise BGPAPIError("Missing 'data' field in API response.")
    return content if details else content["data"]


def get(
    path: str,
    params: dict[str, Any],
    details: bool = True,
    base_url: str | None = None,
    api_key: str | None = None,
) -> Any:
    clean_params = {k: v for k, v in params.items() if v is not None}
    return _request("GET", path, details, base_url, api_key, params=clean_params)


def post(
    path: str,
    json_payload: dict[str, Any],
    details: bool = True,
    base_url: str | None = None,
    api_key: str | None = None,
) -> Any:
    return _request("POST", path, details, base_url, api_key, json=json_payload)
