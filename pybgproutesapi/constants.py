"""Compatibility names. The shared OAuth package owns the service defaults."""

from bgproutes_oauth.utils.config import config

BASE_URL = config.BGP_API_BASE_URL
OAUTH_ISSUER = config.BGP_OAUTH_ISSUER
API_VERSION = "v1"
