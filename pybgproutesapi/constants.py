"""Public client settings, available with or without OAuth support."""

import os

DEFAULT_BASE_URL = "https://api.bgproutes.io"
BASE_URL = os.getenv("BGP_API_BASE_URL", DEFAULT_BASE_URL)
OAUTH_ISSUER = os.getenv("BGP_OAUTH_ISSUER", "https://oauth.bgproutes.io")
API_VERSION = "v1"
