import os
from typing import Any

import requests

from ..constants import API_VERSION
from ..oauth import OAUTH_INSTALL_HINT, api_url, get_session
from .errors import BGPAPIError, OAuthError, handle_error_response


def _csv(val: list[Any] | str | None) -> str | None:
    """Accept list or comma-separated string and return CSV or None."""
    if val is None:
        return None
    if isinstance(val, str):
        return val
    return ",".join(map(str, val))


def _api_key_request(method, path, base_url, api_key, **kwargs):
    """Send a key without the optional OAuth package or a credential store."""
    if api_key == "":
        raise OSError("An explicit API key must not be empty.")
    key = api_key if api_key is not None else os.getenv("BGP_API_KEY")
    if not key:
        raise OAuthError("Pass api_key= or set BGP_API_KEY. " + OAUTH_INSTALL_HINT)

    url = api_url(base_url, api_key=True) + path
    timeout = float(os.getenv("BGP_API_TIMEOUT", "300"))
    with requests.Session() as session:
        session.trust_env = False  # Ignore credentials from .netrc.
        request = requests.Request(method, url, headers={"x-api-key": key}, **kwargs)
        prepared = session.prepare_request(request)
        try:
            response = session.send(prepared, allow_redirects=False, timeout=timeout)
        finally:
            # Responses and transport errors can expose the prepared request.
            prepared.headers.pop("x-api-key", None)
        if 300 <= response.status_code < 400:
            response.close()
            raise BGPAPIError("The API returned a redirect. Check the configured base URL.")
        return response


def _request(method, path, details, base_url, api_key, **kwargs):
    path = f"/{API_VERSION}{path}"
    if get_session is None:
        response = _api_key_request(method, path, base_url, api_key, **kwargs)
    else:
        with get_session("data", base_url=base_url, api_key=api_key) as session:
            response = session.request(method, path, **kwargs)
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
