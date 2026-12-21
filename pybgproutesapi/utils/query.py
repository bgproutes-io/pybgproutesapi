import os
from typing import Any

import requests

from .. import oauth
from ..constants import API_VERSION
from .errors import BGPAPIError, OAuthError, handle_error_response


def _csv(val: list[Any] | str | None) -> str | None:
    """Accept list or comma-separated string and return CSV or None."""
    if val is None:
        return None
    if isinstance(val, str):
        return val
    return ",".join(map(str, val))


def _request(method, path, details, base_url, api_key, **kwargs):
    key = api_key if api_key is not None else os.getenv("BGP_API_KEY")
    if api_key == "":
        raise OSError("An explicit API key must not be empty.")
    origin = oauth.api_url(base_url, api_key=bool(key))
    url = f"{origin}/{API_VERSION}{path}"

    # Never follow a redirect with credentials. In particular, requests does
    # not automatically strip custom x-api-key headers on a change of host.
    with requests.Session() as session:
        if key:
            session.headers["x-api-key"] = key
        else:
            client = oauth._Client(origin)
            credentials = client.credentials()
            session.trust_env = False  # Never replace Bearer with .netrc auth.
            session.headers["Authorization"] = f"Bearer {credentials.access_token}"

        response = session.request(method, url, allow_redirects=False, timeout=300, **kwargs)
        if not key and response.status_code == 401:
            credentials = client.credentials(rejected=credentials)
            session.headers["Authorization"] = f"Bearer {credentials.access_token}"
            response = session.request(method, url, allow_redirects=False, timeout=300, **kwargs)

    if 300 <= response.status_code < 400:
        raise BGPAPIError("The Data API returned a redirect. Check the configured base URL.")
    if not key and response.status_code in (401, 403):
        raise OAuthError(
            "Data API access denied. Check your selected key and run 'bgproutes login'."
        )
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
