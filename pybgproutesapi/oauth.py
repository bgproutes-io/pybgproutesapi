"""Keep OAuth helpers available as public imports in API-key-only installations."""

import os
import re

from .constants import DEFAULT_BASE_URL

__all__ = ["api_url", "login", "logout", "status"]

OAUTH_INSTALL_HINT = (
    "OAuth requires the optional bgproutes-auth package. "
    "See https://github.com/bgproutes-io/pybgproutesapi/blob/main/README.md#oauth for installation."
)

try:
    from bgproutes_auth import BGPAPIError, OAuthError, get_session, login, logout, status
    from bgproutes_auth.oauth import api_url
except ModuleNotFoundError as exc:
    if exc.name != "bgproutes_auth":
        raise

    get_session = None

    class BGPAPIError(Exception):
        """Base class for bgproutes.io client errors."""

    class OAuthError(BGPAPIError):
        """OAuth support is unavailable."""

    def _missing_oauth(*args, **kwargs):
        raise OAuthError(OAUTH_INSTALL_HINT)

    login = logout = status = _missing_oauth

    def api_url(base_url=None, *, api_key=False):
        """Apply the same origin restrictions as the shared API-key client."""
        if base_url is None:
            base_url = os.getenv("BGP_API_BASE_URL", DEFAULT_BASE_URL)
        origin = base_url.rstrip("/") if isinstance(base_url, str) else ""
        match = re.fullmatch(
            r"(?:https://[A-Za-z0-9.-]+|http://127[.]0[.]0[.]1)(?::([0-9]{1,5}))?",
            origin,
        )
        if not match or (match[1] and not 1 <= int(match[1]) <= 65535):
            raise OAuthError("Use an HTTPS origin without a path, or HTTP on 127.0.0.1.")
        return origin
