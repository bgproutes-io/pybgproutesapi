"""Run the Data API contract tests with and without the optional OAuth package."""

import json
import os
import tempfile
import time
import unittest
from contextlib import nullcontext
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

import pybgproutesapi as api
import requests
from pybgproutesapi.utils.errors import BGPAPIError, InvalidAPIKeyError, RateLimitError
from pybgproutesapi.utils.query import post

try:
    import bgproutes_auth as auth
except ModuleNotFoundError as exc:
    if exc.name != "bgproutes_auth":
        raise
    auth = None


class DataClientTests(unittest.TestCase):
    def setUp(self):
        self.calls = []
        self.status = 200
        for context in (
            patch.dict(
                os.environ,
                BGP_API_BASE_URL="https://data.example.org",
                BGP_OAUTH_ISSUER="https://issuer.example.org",
                BGP_API_KEY="",
            ),
            patch.object(requests.Session, "send", side_effect=self.respond),
        ):
            context.start()
            self.addCleanup(context.stop)

    def mock_login(self):
        cache = tempfile.TemporaryDirectory()
        self.addCleanup(cache.cleanup)
        for context in (
            patch("platformdirs.user_cache_dir", return_value=cache.name),
            patch("bgproutes_auth._credentials._native_keyring"),
        ):
            context.start()
            self.addCleanup(context.stop)
        # Existing logins have no service_tokens field. They must survive extraction.
        auth._credentials._native_keyring.return_value.get_password.return_value = json.dumps(
            {
                "client_id": "pybgproutesapi",
                "access_token": "saved-access",
                "refresh_token": "saved-refresh",
                "expires_at": int(time.time()) + 600,
            }
        )

    def respond(self, request, **options):
        self.assertFalse(options["allow_redirects"])
        url = urlsplit(request.url)
        self.calls.append((request.method, url, dict(request.headers)))
        response = requests.Response()
        response.status_code = self.status
        response.request = request
        data = {"bgp": [], "bmp": []}
        if url.path == "/v1/vantage_points":
            data["bgp"] = [{"id": 17, "ip": "192.0.2.1", "asn": 16276}]
        response._content = json.dumps({"data": data, "seconds": 0.1, "bytes": 42}).encode()
        response._content_consumed = True
        return response

    def exercise_all_wrappers(self):
        response = api.vantage_points(vp_asns=[16276], details=True)
        self.assertEqual(response["bytes"], 42)
        self.assertEqual(parse_qs(self.calls[0][1].query)["vp_asns"], ["16276"])
        (vp,) = response["data"]
        self.assertEqual((vp.unique_id, vp.asn), (17, 16276))
        api.routers()
        start, end = "2026-01-01T00:00:00", "2026-01-01T00:01:00"
        api.rib(vp, date=start)
        api.topology(vp, date=start)
        api.count(vp, start, end)
        api.updates([vp] * 101, start, end)
        self.assertEqual(
            [x[1].path for x in self.calls],
            [
                "/v1/" + path
                for path in ("vantage_points", "routers", "rib", "topology", "count", "updates")
            ],
        )
        self.assertEqual(self.calls[-1][0], "POST")

    @unittest.skipIf(auth is None, "requires bgproutes-auth")
    def test_existing_login_is_shared_with_all_wrappers(self):
        self.mock_login()
        self.assertIs(api.login, auth.login)
        self.assertIs(api.logout, auth.logout)
        self.assertIs(api.OAuthError, auth.OAuthError)
        self.assertEqual(api.status(), "Signed in")
        self.exercise_all_wrappers()
        for _, url, headers in self.calls:
            self.assertEqual(url.hostname, "data.example.org")
            self.assertEqual(headers["Authorization"], "Bearer saved-access")
            self.assertNotIn("x-api-key", headers)

    def forbid_keyring(self):
        if auth is None:
            return nullcontext()
        return patch("bgproutes_auth._credentials._native_keyring", side_effect=AssertionError)

    def test_exported_api_key_works_for_all_wrappers_without_oauth(self):
        os.environ["BGP_API_KEY"] = "environment-key"
        del os.environ["BGP_API_BASE_URL"]
        del os.environ["BGP_OAUTH_ISSUER"]
        with self.forbid_keyring():
            self.exercise_all_wrappers()
            self.status = 403
            with self.assertRaises(InvalidAPIKeyError):
                api.routers()
        self.assertEqual(len(self.calls), 7)
        for _, url, headers in self.calls:
            self.assertEqual(url.netloc, "api.bgproutes.io")
            self.assertEqual(headers["x-api-key"], "environment-key")
            self.assertNotIn("Authorization", headers)

    def test_data_key_precedence_and_custom_origin(self):
        os.environ["BGP_API_KEY"] = "environment-key"
        with self.forbid_keyring():
            api.routers(api_key="explicit-key", base_url="https://custom.example.org")
            post("/updates", {"flag": True})
            with self.assertRaises(OSError):
                api.routers(api_key="")
        self.assertEqual(self.calls[0][1].hostname, "custom.example.org")
        for call, key in zip(self.calls, ["explicit-key", "environment-key"], strict=True):
            self.assertEqual(call[2]["x-api-key"], key)
            self.assertNotIn("Authorization", call[2])

    @unittest.skipIf(auth is None, "requires bgproutes-auth")
    def test_original_error_types(self):
        self.mock_login()
        for status, error, key in (
            (403, api.OAuthError, None),
            (429, RateLimitError, None),
            (302, BGPAPIError, None),
            (403, InvalidAPIKeyError, "legacy"),
            (302, BGPAPIError, "legacy"),
        ):
            self.status = status
            with self.assertRaises(error):
                api.routers(api_key=key)
        self.assertEqual(len(self.calls), 5)

    @unittest.skipUnless(auth is None, "requires an API-key-only installation")
    def test_missing_auth_has_actionable_errors(self):
        with self.assertRaisesRegex(api.OAuthError, "BGP_API_KEY"):
            api.routers()
        for helper in (api.login, api.logout, api.status):
            with self.assertRaisesRegex(api.OAuthError, "bgproutes-auth"):
                helper()
        self.assertEqual(self.calls, [])

    def test_key_requests_reject_redirects_and_unsafe_origins(self):
        for origin in ("http://data.example.org", "https://data.example.org:65536",
                       "https://data.example.org/path", "http://127.0.0.1.example.org"):
            with self.subTest(origin=origin), self.assertRaises(api.OAuthError):
                api.routers(api_key="test-key", base_url=origin)
        self.assertEqual(self.calls, [])
        self.status = 302
        with self.assertRaises(BGPAPIError):
            api.routers(api_key="test-key")
        self.assertEqual(len(self.calls), 1)

    def test_api_key_removed_from_transport_error(self):
        def fail(request, **kwargs):
            raise requests.ConnectionError("Offline", request=request)

        with patch.object(requests.Session, "send", side_effect=fail):
            with self.assertRaises(requests.ConnectionError) as caught:
                api.routers(api_key="test-key")
        self.assertNotIn("x-api-key", caught.exception.request.headers)
