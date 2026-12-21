"""Compatibility imports. New applications can use bgproutes_oauth directly."""

from bgproutes_oauth import login, logout, status
from bgproutes_oauth.oauth import api_url

__all__ = ["api_url", "login", "logout", "status"]
