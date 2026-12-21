"""Local OAuth integration tests. No production service or system credentials are used."""

import base64
import hashlib
import io
import json
import os
import tempfile
import threading
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stderr, redirect_stdout
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest.mock import patch
from urllib.parse import parse_qsl, urlencode, urlsplit

import requests

import pybgproutesapi as api
from pybgproutesapi import _credentials, oauth
from pybgproutesapi.__main__ import main
from pybgproutesapi.utils.errors import BGPAPIError, InvalidAPIKeyError, RateLimitError
from pybgproutesapi.utils.query import post


class MemoryKeyring:
    def __init__(self):
        self.items = {}

    def get_password(self, service, user):
        return self.items.get((service, user))

    def set_password(self, service, user, value):
        self.items[service, user] = value

    def delete_password(self, service, user):
        del self.items[service, user]


class KeyringPolicyTests(unittest.TestCase):
    def test_refuses_unrecognized_storage(self):
        unsafe = MemoryKeyring()
        with (
            patch("keyring.get_keyring", return_value=unsafe),
            self.assertRaisesRegex(api.OAuthError, "No supported OS keyring"),
        ):
            _credentials._native_keyring()


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def reply(self, body, status=200):
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        if status == 302:
            self.send_header("Location", "/unexpected")
        self.end_headers()
        self.wfile.write(json.dumps(body).encode())

    def do_GET(self):
        path = urlsplit(self.path)
        if path.path == "/.well-known/oauth-authorization-server":
            self.reply(self.server.metadata)
        elif path.path == "/authorize":
            params = dict(parse_qsl(path.query))
            self.server.authorization = params
            self.send_response(302)
            self.send_header(
                "Location",
                params["redirect_uri"]
                + "?"
                + urlencode(
                    {
                        "code": "one-time-code",
                        "state": params["state"],
                        "iss": self.server.origin,
                        **self.server.callback,
                    }
                ),
            )
            self.end_headers()
        else:
            self.api_request(path.path, dict(parse_qsl(path.query)))

    def do_POST(self):
        body = self.rfile.read(int(self.headers["Content-Length"]))
        if self.path == "/register":
            self.server.registration = json.loads(body)
            self.reply({"client_id": "native", "token_endpoint_auth_method": "none"}, 201)
        elif self.path == "/device-authorization":
            self.server.device_form = dict(parse_qsl(body.decode()))
            self.reply(self.server.challenge)
        elif self.path == "/token":
            form = dict(parse_qsl(body.decode()))
            self.server.tokens.append(form)
            if self.server.poll_errors:
                self.reply({"error": self.server.poll_errors.pop(0)}, 400)
                return
            if self.server.token_error:
                self.reply({"error": self.server.token_error}, 400)
                return
            number = len(self.server.tokens)
            self.reply(
                {
                    "access_token": f"access-{number}",
                    "refresh_token": f"refresh-{number}",
                    "token_type": "Bearer",
                    "scope": "bgp:read",
                    "expires_in": 3600,
                    **self.server.token_fields,
                }
            )
        elif self.path == "/revoke":
            self.server.revoked = dict(parse_qsl(body.decode()))
            self.reply({}, self.server.revoke_status)
        else:
            self.api_request(self.path, json.loads(body))

    def api_request(self, path, params):
        self.server.calls.append((self.command, path, params, self.headers))
        status = self.server.statuses.pop(0) if self.server.statuses else 200
        data = {"bgp": [], "bmp": []}
        if path == "/v1/vantage_points":
            data["bgp"] = [{"id": 17, "ip": "192.0.2.1", "asn": 16276}]
        self.reply({"data": data, "seconds": 0.1, "bytes": 42}, status)


class OAuthTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.servers = []
        for _ in range(2):
            server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
            server.origin = f"http://127.0.0.1:{server.server_port}"
            threading.Thread(target=server.serve_forever, daemon=True).start()
            cls.servers.append(server)
            cls.addClassCleanup(server.server_close)
            cls.addClassCleanup(server.shutdown)
        cls.issuer, cls.data = cls.servers

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.keyring = MemoryKeyring()
        for p in (
            patch.dict(
                os.environ,
                {
                    "BGP_API_BASE_URL": self.data.origin,
                    "BGP_OAUTH_ISSUER": self.issuer.origin,
                    "NO_PROXY": "127.0.0.1",
                },
            ),
            patch.object(_credentials, "_native_keyring", return_value=self.keyring),
            patch("platformdirs.user_cache_dir", return_value=temp.name),
        ):
            p.start()
            self.addCleanup(p.stop)
        os.environ.pop("BGP_API_KEY", None)
        self.data.calls, self.data.statuses = [], []
        self.issuer.tokens, self.issuer.callback, self.issuer.token_fields = [], {}, {}
        self.issuer.token_error = None
        self.issuer.poll_errors = []
        self.issuer.challenge = {
            "user_code": "ABCD-2345",
            "device_code": "x" * 43,
            "interval": 1,
            "expires_in": 600,
            "verification_uri": self.issuer.origin + "/device",
        }
        self.issuer.revoke_status = 200
        origin = self.issuer.origin
        self.issuer.metadata = {
            "issuer": origin,
            "code_challenge_methods_supported": ["S256"],
            "authorization_endpoint": origin + "/authorize",
            "device_authorization_endpoint": origin + "/device-authorization",
            "registration_endpoint": origin + "/register",
            "token_endpoint": origin + "/token",
            "revocation_endpoint": origin + "/revoke",
            "authorization_response_iss_parameter_supported": True,
        }

    def browser(self, url):
        self.visit = self.executor.submit(requests.get, url, timeout=4)
        return True

    def login(self, cli=False):
        with (
            ThreadPoolExecutor(max_workers=1) as self.executor,
            patch("webbrowser.open", side_effect=self.browser),
        ):
            if cli:
                self.assertIn("Signed in", self.command("login"))
            else:
                api.login(timeout=4)
            self.assertEqual(self.visit.result().status_code, 200)

    def command(self, *args):
        output = io.StringIO()
        with (
            patch("sys.argv", ["bgproutes", *args]),
            redirect_stdout(output),
            redirect_stderr(output),
        ):
            self.assertEqual(main(), 0)
        for secret in ("access-1", "refresh-1", "one-time-code"):
            self.assertNotIn(secret, output.getvalue())
        return output.getvalue()

    def test_device_login_without_endpoint_environment_variables(self):
        del os.environ["BGP_OAUTH_ISSUER"], os.environ["BGP_API_BASE_URL"]
        defaults = (self.issuer.origin, self.data.origin)
        with (
            patch.object(oauth, "_installation_defaults", return_value=defaults),
            patch.object(oauth.time, "sleep"),
        ):
            self.assertIn(self.data.origin, self.command("login", "--device"))
            self.assertEqual(self.issuer.device_form["resource"], self.data.origin)
            self.assertIn("Signed in", self.command("status"))
            api.vantage_points()
            self.assertEqual(self.data.calls[-1][3]["Authorization"], "Bearer access-1")
            self.command("logout")
            self.assertFalse(self.keyring.items)

    def test_device_login_polling_and_refresh(self):
        self.issuer.poll_errors = ["authorization_pending", "slow_down", "authorization_pending"]
        with (
            patch.object(oauth, "CallbackServer", side_effect=AssertionError),
            patch("webbrowser.open", side_effect=AssertionError),
            patch.object(oauth.time, "sleep") as sleep,
        ):
            output = self.command("login", "--device")
        self.assertEqual([args[0][0] for args in sleep.call_args_list], [1, 1, 6, 6])
        self.assertIn(self.issuer.origin + "/device", output)
        self.assertIn("ABCD-2345", output)
        self.assertNotIn("x" * 43, output)
        self.assertEqual(
            self.issuer.device_form,
            {"resource": self.data.origin, "scope": "bgp:read", "client_id": "pybgproutesapi"},
        )
        self.assertEqual(
            self.issuer.tokens[-1],
            {
                "client_id": "pybgproutesapi",
                "grant_type": oauth.DEVICE_GRANT,
                "device_code": "x" * 43,
                "resource": self.data.origin,
            },
        )
        old = oauth._Client().store.load()
        self.data.statuses = [401, 200]
        api.vantage_points()
        self.assertEqual(self.issuer.tokens[-1]["grant_type"], "refresh_token")
        self.assertEqual(old.login_id, oauth._Client().store.load().login_id)
        with patch.object(oauth.time, "sleep"):
            self.command("login", "--device")
        with self.assertRaisesRegex(api.OAuthError, "active login changed"):
            oauth._Client().credentials(rejected=old)
        self.command("logout")
        self.assertFalse(self.keyring.items)

    def test_device_rejects_bad_metadata_and_verification_uri(self):
        with patch.object(oauth.time, "sleep", side_effect=AssertionError):
            for url in ("https://other.invalid/device", self.issuer.origin + "/device?code=evil"):
                self.issuer.challenge["verification_uri"] = url
                with self.assertRaisesRegex(api.OAuthError, "Invalid device"):
                    api.login(device=True)
            self.issuer.metadata.pop("device_authorization_endpoint")
            with self.assertRaisesRegex(api.OAuthError, "does not support"):
                api.login(device=True)
        self.assertFalse(self.issuer.tokens)

    def test_device_denial_expiry_and_backoff(self):
        with redirect_stdout(io.StringIO()), patch.object(oauth.time, "sleep") as sleep:
            for error, message in (("access_denied", "denied"), ("expired_token", "expired")):
                self.issuer.poll_errors = [error]
                with self.assertRaisesRegex(api.OAuthError, message):
                    api.login(device=True)
            self.assertFalse(self.keyring.items)
            with self.assertRaisesRegex(api.OAuthError, "expired"):
                api.login(device=True, timeout=0)
            sleep.reset_mock()
            with (
                patch.object(
                    oauth._Client,
                    "exchange",
                    side_effect=[oauth._PollAgain("timeout"), api.OAuthError("denied")],
                ),
                self.assertRaisesRegex(api.OAuthError, "denied"),
            ):
                api.login(device=True)
            self.assertEqual([entry.args[0] for entry in sleep.call_args_list], [1, 2])

    def test_browser_signin_pkce_and_cli_logout(self):
        self.assertIn("Signed out", self.command("status"))
        self.login(cli=True)
        self.assertIn("Signed in", self.command("status"))
        registration = self.issuer.registration
        params = self.issuer.authorization
        (form,) = self.issuer.tokens
        self.assertEqual(registration["token_endpoint_auth_method"], "none")
        self.assertIn("refresh_token", registration["grant_types"])
        self.assertEqual(registration["redirect_uris"], [params["redirect_uri"]])
        self.assertRegex(params["redirect_uri"], r"^http://127\.0\.0\.1:\d+/callback$")
        self.assertEqual(params["resource"], self.data.origin)
        self.assertEqual(params["scope"], "bgp:read")
        self.assertEqual(form["resource"], self.data.origin)
        self.assertEqual(form["redirect_uri"], params["redirect_uri"])
        self.assertEqual(form["code"], "one-time-code")
        self.assertEqual(form["client_id"], "native")
        self.assertNotIn("client_secret", form)
        self.assertEqual(params["code_challenge_method"], "S256")
        digest = hashlib.sha256(form["code_verifier"].encode()).digest()
        self.assertEqual(
            params["code_challenge"], base64.urlsafe_b64encode(digest).decode().rstrip("=")
        )
        self.assertIn("Signed out", self.command("logout"))
        self.assertEqual(self.issuer.revoked, {"client_id": "native", "token": "refresh-1"})
        self.assertFalse(self.keyring.items)
        with self.assertRaisesRegex(api.OAuthError, "bgproutes login"):
            api.vantage_points()

    def test_six_wrappers_get_post_details_and_key_precedence(self):
        self.login()
        response = api.vantage_points(vp_asns=[16276], details=True)
        self.assertEqual(response["bytes"], 42)
        self.assertEqual(self.data.calls[0][2]["vp_asns"], "16276")
        (vp,) = response["data"]
        self.assertEqual((vp.unique_id, vp.asn), (17, 16276))
        api.routers()
        start, end = "2026-01-01T00:00:00", "2026-01-01T00:01:00"
        api.rib(vp, date=start)
        api.topology(vp, date=start)
        api.count(vp, start, end)
        api.updates([vp] * 101, start, end)
        self.assertEqual(
            [x[1] for x in self.data.calls],
            [
                "/v1/" + path
                for path in ("vantage_points", "routers", "rib", "topology", "count", "updates")
            ],
        )
        self.assertEqual(self.data.calls[-1][0], "POST")
        for _, _, _, headers in self.data.calls:
            self.assertEqual(headers["Authorization"], "Bearer access-1")
            self.assertNotIn("x-api-key", headers)
        os.environ["BGP_API_KEY"] = "environment-key"
        with patch.object(_credentials, "_native_keyring", side_effect=AssertionError):
            api.routers(api_key="explicit-key")
            post("/updates", {"flag": True})
        for call, key in zip(
            self.data.calls[-2:], ["explicit-key", "environment-key"], strict=True
        ):
            self.assertEqual(call[3]["x-api-key"], key)
            self.assertNotIn("Authorization", call[3])

    def test_parallel_refresh_rotates_once_and_retries_only_one_401(self):
        self.login()
        with patch("time.time", return_value=time.time() + 3700), ThreadPoolExecutor(4) as pool:
            list(pool.map(lambda _: api.routers(), range(4)))
        self.assertEqual(len(self.issuer.tokens), 2)
        self.assertEqual(
            self.issuer.tokens[-1],
            {
                "grant_type": "refresh_token",
                "resource": self.data.origin,
                "refresh_token": "refresh-1",
                "client_id": "native",
            },
        )
        self.data.statuses = [401, 200]
        post("/updates", {"vp_bgp_ids": "17"})
        self.assertEqual(self.issuer.tokens[-1]["refresh_token"], "refresh-2")
        self.assertEqual(self.data.calls[-1][3]["Authorization"], "Bearer access-3")
        self.assertEqual(self.data.calls[-1][2], self.data.calls[-2][2])
        self.data.statuses = [401, 401]
        with self.assertRaises(api.OAuthError):
            api.routers()
        self.assertEqual(len(self.issuer.tokens), 4)

    def test_revoked_refresh_discards_local_session(self):
        self.login()
        self.issuer.token_error = "invalid_grant"
        self.data.statuses = [401]
        with self.assertRaisesRegex(api.OAuthError, "revoked"):
            api.routers()
        self.assertEqual(api.status(), "Signed out")
        self.assertEqual(len(self.data.calls), 1)

    def test_retry_cannot_use_another_login(self):
        self.login()
        client = oauth._Client()
        previous = client.credentials()
        client.store.save(
            _credentials.Credentials("other-client", "other-token", None, int(time.time()) + 600)
        )
        with self.assertRaisesRegex(api.OAuthError, "login changed"):
            client.credentials(rejected=previous)
        self.assertEqual(len(self.issuer.tokens), 1)

    def test_login_can_replace_corrupted_credentials(self):
        self.login()
        (key,) = self.keyring.items.keys()
        self.keyring.items[key] = "invalid"
        with self.assertRaises(api.OAuthError):
            api.status()
        self.login()
        self.assertEqual(api.status(), "Signed in")

    def test_refresh_without_replacement_keeps_previous_refresh_token(self):
        self.login()
        original_exchange = oauth._request

        def omit_refresh(url, **kwargs):
            result = original_exchange(url, **kwargs)
            if url.endswith("/token"):
                result.pop("refresh_token")
            return result

        self.data.statuses = [401]
        with patch.object(oauth, "_request", side_effect=omit_refresh):
            api.routers()
        self.assertEqual(oauth._Client().store.load().refresh_token, "refresh-1")

    def test_data_calls_never_open_a_browser(self):
        with patch("webbrowser.open") as browser, self.assertRaises(api.OAuthError):
            api.vantage_points()
        browser.assert_not_called()
        self.assertEqual(self.data.calls, [])

    def test_forbidden_rate_limit_and_redirect_are_never_retried(self):
        self.login()
        self.data.statuses = [403, 429, 302, 403, 302]
        for error in (api.OAuthError, RateLimitError, BGPAPIError):
            with self.assertRaises(error):
                api.routers()
        with self.assertRaises(InvalidAPIKeyError):
            api.routers(api_key="explicit-key")
        with self.assertRaisesRegex(BGPAPIError, "redirect"):
            api.routers(api_key="explicit-key")
        self.assertEqual(len(self.data.calls), 5)
        self.assertEqual(len(self.issuer.tokens), 1)

    def test_logout_clears_credentials_on_revocation_failure(self):
        self.login()
        self.issuer.revoke_status = 503
        with self.assertRaisesRegex(api.OAuthError, "revocation"):
            api.logout()
        self.assertFalse(self.keyring.items)

    def test_session_is_bound_to_both_issuer_and_resource(self):
        self.login()
        with self.assertRaises(api.OAuthError):
            api.routers(base_url="https://other.example")
        with (
            patch.dict(os.environ, BGP_OAUTH_ISSUER="https://other.example"),
            self.assertRaises(api.OAuthError),
        ):
            api.routers()
        for origin in (
            "http://other.example",
            "https://u@other.example",
            "https://bgproutes.io/mcp",
        ):
            with self.assertRaises(api.OAuthError):
                api.routers(base_url=origin)
        self.assertEqual(self.data.calls, [])

    def test_rejects_mismatched_metadata_or_unsafe_endpoint(self):
        for key, value in (
            ("issuer", "https://other.example"),
            ("token_endpoint", self.issuer.origin + ".other.example/token"),
            ("code_challenge_methods_supported", ["plain"]),
        ):
            with patch.dict(self.issuer.metadata, {key: value}), self.assertRaises(api.OAuthError):
                api.login()
        self.assertFalse(self.issuer.tokens)

    def test_callback_issuer_and_denial(self):
        for params in (
            {"iss": "https://other.example"},
            {"error": "access_denied"},
            {"error": "invalid_target"},
        ):
            self.issuer.callback = params
            with self.assertRaises(api.OAuthError):
                self.login()
        self.assertFalse(self.issuer.tokens)
        self.assertFalse(self.keyring.items)

    def test_bad_callback_does_not_consume_the_login(self):
        def browser(url):
            params = dict(parse_qsl(urlsplit(url).query))
            redirect = params["redirect_uri"]

            def visit():
                invalid = {"code": "fake-code", "state": "wrong", "iss": self.issuer.origin}
                wrong = requests.get(redirect, params=invalid, timeout=4)
                self.assertEqual(wrong.status_code, 400)
                duplicate = requests.get(
                    redirect, params=list(invalid.items()) + [("state", params["state"])], timeout=4
                )
                self.assertEqual(duplicate.status_code, 400)
                return requests.get(url, timeout=4)

            self.visit = self.executor.submit(visit)
            return True

        with patch.object(self, "browser", browser):
            self.login()
        self.assertEqual(self.issuer.tokens[0]["code"], "one-time-code")

    def test_timeout_and_invalid_token(self):
        with (
            patch("webbrowser.open", return_value=True),
            self.assertRaisesRegex(api.OAuthError, "timed out"),
        ):
            api.login(timeout=0.01)
        self.issuer.token_fields = {"resource": "https://bgproutes.io/mcp"}
        with self.assertRaises(api.OAuthError):
            self.login()
        self.assertFalse(self.keyring.items)

    def test_stored_values_and_keyring_errors_are_redacted(self):
        self.login()
        self.assertNotIn("access-1", repr(oauth._Client().store.load()))
        with patch.object(self.keyring, "get_password", side_effect=RuntimeError("refresh-1")):
            with self.assertRaises(api.OAuthError) as error:
                api.status()
            self.assertNotIn("refresh-1", str(error.exception))
