from bgproutes_oauth import BGPAPIError, OAuthError

__all__ = [
    "BGPAPIError",
    "BadRequestError",
    "InvalidAPIKeyError",
    "NotFoundError",
    "OAuthError",
    "RateLimitError",
    "ServerError",
    "handle_error_response",
]


class InvalidAPIKeyError(BGPAPIError):
    """Raised when an invalid API key is provided."""


class RateLimitError(BGPAPIError):
    """Raised when rate limit is exceeded or concurrent queries are blocked."""


class BadRequestError(BGPAPIError):
    """Raised when the API receives malformed input."""


class NotFoundError(BGPAPIError):
    """Raised when the requested resource does not exist."""


class ServerError(BGPAPIError):
    """Raised when the server returns a 5xx error."""


def handle_error_response(response, content):
    detail = content.get("detail") if isinstance(content, dict) else None
    status = response.status_code

    if status == 403:
        raise InvalidAPIKeyError(f"Invalid API key: {detail}")
    elif status == 429:
        raise RateLimitError(f"Rate limit exceeded: {detail}")
    elif status == 400:
        raise BadRequestError(f"Invalid request: {detail}")
    elif status == 404:
        raise NotFoundError(f"Not found: {detail}")
    elif 500 <= status < 600:
        raise ServerError(f"Server error ({status}): {detail}")
    else:
        raise BGPAPIError(f"Unexpected error ({status}): {detail}")
