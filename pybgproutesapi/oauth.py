"""Compatibility imports. New applications can use bgproutes_auth directly."""

from bgproutes_auth import login, logout, status
from bgproutes_auth.oauth import api_url

__all__ = ["api_url", "login", "logout", "status"]
