"""Data API login using browser PKCE or the OAuth device authorization grant."""

import base64
import hashlib
import json
import os
import re
import secrets
import sys
import time
from functools import cache
from pathlib import Path
from urllib.parse import urlencode, urlsplit

import requests

from ._callback import CallbackServer
from ._credentials import Credentials, CredentialStore
from .constants import BASE_URL, OAUTH_ISSUER
from .utils.errors import OAuthError

SCOPE = "bgp:read"
DEVICE_CLIENT = "pybgproutesapi"
DEVICE_GRANT = "urn:ietf:params:oauth:grant-type:device_code"


@cache
def _installation_defaults():
    """Optional OAuth-only defaults for an isolated deployment of this Python environment."""
    path = Path(sys.prefix) / "etc" / "pybgproutesapi" / "oauth.json"
    try:
        settings = json.loads(path.read_text(encoding="utf-8"))
        issuer = settings["issuer"]
        resource = settings["api_base_url"]
        if not isinstance(issuer, str) or not isinstance(resource, str):
            raise TypeError
        return _origin(issuer.rstrip("/")), _origin(resource.rstrip("/"))
    except FileNotFoundError:
        return OAUTH_ISSUER, BASE_URL
    except (OSError, ValueError, KeyError, TypeError):
        raise OAuthError(f"Cannot read OAuth settings in {path}.") from None


def api_url(base_url=None, *, api_key=False):
    if base_url is None:
        base_url = os.getenv("BGP_API_BASE_URL")
    if base_url is None:
        # A local OAuth test installation must never redirect regular API keys.
        base_url = BASE_URL if api_key else _installation_defaults()[1]
    return base_url.rstrip("/")


def _origin(value):
    # Restrict HTTP to literal loopback for local test servers and SSH forwards.
    if re.fullmatch(r"https?://[A-Za-z0-9.-]+(?::[0-9]{1,5})?", value):
        url = urlsplit(value)
        try:
            if url.port != 0 and (url.scheme == "https" or url.hostname == "127.0.0.1"):
                return value
        except ValueError:
            pass
    raise OAuthError("OAuth requires an HTTPS origin without a path, or HTTP on 127.0.0.1.")


class _InvalidGrant(OAuthError):
    pass


class _PollAgain(OAuthError):
    """Only the device token exchange may retry these conditions."""


def _request(url, *, data=None, payload=None, revoke=False):
    """Do not forward credentials on redirects or include response bodies in errors."""
    try:
        with requests.Session() as session:
            session.trust_env = False  # Ignore implicit .netrc credentials.
            response = session.request(
                "POST" if data is not None or payload is not None else "GET",
                url,
                data=data,
                json=payload,
                allow_redirects=False,
                timeout=(5, 15),
            )
            if revoke and response.status_code in (200, 204):
                return
            result = response.json()
    except requests.Timeout:
        if data and data.get("grant_type") == DEVICE_GRANT:
            raise _PollAgain("timeout") from None
        raise OAuthError("The OAuth service timed out.") from None
    except (requests.RequestException, ValueError):
        raise OAuthError("Could not reach the OAuth service or read its response.") from None
    if not isinstance(result, dict):
        raise OAuthError("Invalid OAuth response.")
    if response.status_code not in (200, 201) or "error" in result:
        if data and data.get("grant_type") == DEVICE_GRANT and response.status_code == 400:
            error = result.get("error")
            if error in ("authorization_pending", "slow_down"):
                raise _PollAgain(error)
            if error == "access_denied":
                raise OAuthError("Device authorization was denied.")
            if error == "expired_token":
                raise OAuthError("Device code expired. Run 'bgproutes login --device' again.")
        if result.get("error") == "invalid_grant":
            raise _InvalidGrant(
                "The authorization has expired or was revoked. Run 'bgproutes login'."
            )
        if result.get("error") == "invalid_target":
            raise OAuthError("This issuer does not authorize the requested Data API resource.")
        raise OAuthError(f"OAuth request failed (HTTP {response.status_code}).")
    return result


class _Client:
    def __init__(self, base_url=None):
        issuer = os.getenv("BGP_OAUTH_ISSUER")
        if issuer is None:
            issuer = _installation_defaults()[0]
        self.issuer = _origin(issuer.rstrip("/"))
        self.resource = _origin(api_url(base_url))
        self.store = CredentialStore(self.issuer, self.resource)

    def discover(self, *, device=False):
        metadata = _request(self.issuer + "/.well-known/oauth-authorization-server")
        if metadata.get("issuer") != self.issuer:
            raise OAuthError("The OAuth discovery issuer did not match the configured issuer.")
        endpoints = ["token_endpoint", "revocation_endpoint"]
        if device:
            if not metadata.get("device_authorization_endpoint"):
                raise OAuthError("This issuer does not support device login.")
            endpoints.append("device_authorization_endpoint")
        else:
            endpoints.extend(["authorization_endpoint", "registration_endpoint"])
        for name in endpoints:
            endpoint = metadata.get(name)
            if (
                not isinstance(endpoint, str)
                or not endpoint.startswith(self.issuer + "/")
                or any(char in endpoint for char in "?#\\")
            ):
                raise OAuthError(f"Missing or untrusted {name} in OAuth discovery.")
        return metadata

    def exchange(self, endpoint, client_id, *, login_id=None, **grant):
        started = int(time.time())
        result = _request(
            endpoint, data={"client_id": client_id, "resource": self.resource, **grant}
        )
        lifetime = result.get("expires_in")
        if (
            str(result.get("token_type")).lower() != "bearer"
            or result.get("scope", SCOPE) != SCOPE
            or result.get("resource", self.resource) != self.resource
            or type(lifetime) is not int
            or lifetime <= 0
        ):
            raise OAuthError(
                "The authorization server returned an invalid Data API token response."
            )
        return Credentials(
            client_id=client_id,
            access_token=result.get("access_token"),
            refresh_token=result.get("refresh_token", grant.get("refresh_token")),
            expires_at=started + lifetime,
            login_id=login_id,
        )

    def credentials(self, rejected: Credentials | None = None) -> Credentials:
        # The issuer rotates refresh tokens. Reload under the lock in case another
        # process already replaced the token that just received HTTP 401.
        with self.store.locked():
            saved = self.store.load()
            if saved is None:
                raise OAuthError("No Data API login. Run 'bgproutes login' or set BGP_API_KEY.")
            if rejected and (saved.client_id, saved.login_id) != (
                rejected.client_id,
                rejected.login_id,
            ):
                raise OAuthError("The active login changed during this request. Retry explicitly.")
            if not saved.expiring and (not rejected or saved.access_token != rejected.access_token):
                return saved
            if not saved.refresh_token:
                raise OAuthError("Session expired. Run 'bgproutes login' again.")
            endpoint = self.discover(device=saved.client_id == DEVICE_CLIENT)["token_endpoint"]
            try:
                new = self.exchange(
                    endpoint,
                    saved.client_id,
                    login_id=saved.login_id,
                    grant_type="refresh_token",
                    refresh_token=saved.refresh_token,
                )
            except _InvalidGrant:
                self.store.delete()
                raise
            self.store.save(new)
            return new


def _device_login(client, metadata, timeout):
    started = time.monotonic()
    challenge = _request(
        metadata["device_authorization_endpoint"],
        data={"client_id": DEVICE_CLIENT, "scope": SCOPE, "resource": client.resource},
    )
    url = challenge.get("verification_uri")
    code = challenge.get("user_code")
    device = challenge.get("device_code")
    lifetime = challenge.get("expires_in")
    interval = challenge.get("interval", 5)
    if (
        url != client.issuer + "/device"
        or not isinstance(code, str)
        or not re.fullmatch(r"[A-Z2-9]{4}-[A-Z2-9]{4}", code)
        or not isinstance(device, str)
        or not re.fullmatch(r"[A-Za-z0-9_-]{43}", device)
        or type(lifetime) is not int
        or not 1 <= lifetime <= 3600
        or type(interval) is not int
        or not 1 <= interval <= lifetime
    ):
        raise OAuthError("Invalid device authorization response.")
    deadline = started + (min(timeout, lifetime) if timeout is not None else lifetime)
    print(
        f"Open {url} on your phone or computer.\n\n"
        f"Enter the code  {code}  and choose your historical API key.\n"
        "Keep this code private. Waiting for approval…",
        flush=True,
    )
    while True:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            break
        time.sleep(min(interval, remaining))
        if time.monotonic() >= deadline:
            break
        try:
            return client.exchange(
                metadata["token_endpoint"],
                DEVICE_CLIENT,
                login_id=secrets.token_urlsafe(16),
                grant_type=DEVICE_GRANT,
                device_code=device,
            )
        except _PollAgain as retry:
            if str(retry) == "slow_down":
                interval += 5
            elif str(retry) == "timeout":
                interval *= 2
    raise OAuthError("Device code expired. Run 'bgproutes login --device' again.")


def login(*, open_browser=True, port=0, timeout=None, device=False):
    """Sign in once on this computer and store the selected Data API authorization."""
    client = _Client()
    # Check keyring availability before asking the user for consent.
    with client.store.locked():
        client.store.check_available()
    if device and port:
        raise OAuthError("Device login does not use a callback port.")
    metadata = client.discover(device=device)
    if device:
        credentials = _device_login(client, metadata, timeout)
    else:
        credentials = _browser_login(
            client, metadata, open_browser, port, 300 if timeout is None else timeout
        )
    with client.store.locked():
        client.store.save(credentials)


def _browser_login(client, metadata, open_browser, port, timeout):
    methods = metadata.get("code_challenge_methods_supported")
    if not isinstance(methods, list) or "S256" not in methods:
        raise OAuthError("The authorization server must support S256 PKCE.")
    verifier = secrets.token_urlsafe(48)
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    challenge = base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")

    with CallbackServer(port) as callback:
        registration = _request(
            metadata["registration_endpoint"],
            payload={
                "client_name": "bgproutes.io Python client",
                "redirect_uris": [callback.redirect_uri],
                "token_endpoint_auth_method": "none",
                "grant_types": ["authorization_code", "refresh_token"],
                "response_types": ["code"],
                "scope": SCOPE,
            },
        )
        client_id = registration.get("client_id")
        if (
            not isinstance(client_id, str)
            or not client_id
            or registration.get("token_endpoint_auth_method", "none") != "none"
        ):
            raise OAuthError("The issuer did not register a public OAuth client.")
        query = urlencode(
            {
                "client_id": client_id,
                "response_type": "code",
                "redirect_uri": callback.redirect_uri,
                "state": callback.state,
                "scope": SCOPE,
                "resource": client.resource,
                "code_challenge": challenge,
                "code_challenge_method": "S256",
            }
        )
        code = callback.receive(
            metadata["authorization_endpoint"] + "?" + query,
            client.issuer,
            open_browser=open_browser,
            timeout=timeout,
        )
    return client.exchange(
        metadata["token_endpoint"],
        client_id,
        grant_type="authorization_code",
        code=code,
        code_verifier=verifier,
        redirect_uri=callback.redirect_uri,
    )


def status():
    """Report local state without displaying credentials, refreshing or contacting the issuer."""
    client = _Client()
    with client.store.locked():
        saved = client.store.load()
    if saved is None:
        return "Signed out"
    if saved.expiring:
        return "Refresh required" if saved.refresh_token else "Login expired"
    return "Signed in"


def logout():
    """Revoke this client's grant and remove the saved credentials even when offline."""
    client = _Client()
    with client.store.locked():
        saved = client.store.load()
        if saved is None:
            return
        try:
            endpoint = client.discover(device=saved.client_id == DEVICE_CLIENT)[
                "revocation_endpoint"
            ]
            _request(
                endpoint,
                data={
                    "client_id": saved.client_id,
                    "token": saved.refresh_token or saved.access_token,
                },
                revoke=True,
            )
        except OAuthError:
            raise OAuthError(
                "Local login cleared. Could not confirm revocation on the server."
            ) from None
        finally:
            client.store.delete()
