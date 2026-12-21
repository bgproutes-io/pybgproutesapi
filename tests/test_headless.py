"""Headless logins and installation-specific OAuth defaults."""

import json
import os
import secrets
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from pybgproutesapi import _credentials, oauth
from pybgproutesapi._linux_keyring import LinuxKeyring
from pybgproutesapi.utils.errors import OAuthError


class KeyringTests(unittest.TestCase):
    def setUp(self):
        self.store = _credentials.CredentialStore("https://id.invalid", "https://api.invalid")

    def test_locked_desktop_store_does_not_switch_backends(self):
        with (
            patch("pybgproutesapi._credentials._native_keyring") as native,
            patch("pybgproutesapi._linux_keyring.LinuxKeyring") as kernel,
        ):
            native.return_value.get_password.side_effect = RuntimeError("private message")
            with self.assertRaisesRegex(OAuthError, "Cannot access the OS keyring"):
                self.store.load()
            kernel.assert_not_called()

    def test_unrecognized_backend_uses_linux_keyring(self):
        with (
            patch("keyring.get_keyring", return_value=object()),
            patch.object(sys, "platform", "linux"),
            patch("pybgproutesapi._linux_keyring.LinuxKeyring") as kernel,
        ):
            kernel.return_value.get_password.return_value = None
            self.assertIsNone(self.store.load())
            self.store.delete()
            kernel.assert_called_once_with()
            kernel.return_value.delete_password.assert_called_once_with(self.store.service, "oauth")

    def test_blocked_kernel_keyring_does_not_write_a_file(self):
        with (
            patch("keyring.get_keyring", return_value=object()),
            patch.object(sys, "platform", "linux"),
            patch("pybgproutesapi._linux_keyring.LinuxKeyring", side_effect=PermissionError),
            self.assertRaisesRegex(OAuthError, "kernel keyring is unavailable"),
        ):
            self.store.check_available()

    @unittest.skipUnless(sys.platform == "linux", "Requires Linux")
    def test_linux_keyring_shared_with_an_independent_process(self):
        try:
            ring = LinuxKeyring()
        except (OSError, AttributeError):
            self.skipTest("Linux persistent keyrings are unavailable")
        # Never read or replace a real login.
        service = "pybgproutesapi-test-" + secrets.token_hex(16)
        program = (
            "import sys; from pybgproutesapi._linux_keyring import LinuxKeyring; "
            "print(LinuxKeyring().get_password(sys.argv[1], 'oauth'))"
        )

        def read():
            return subprocess.check_output(
                [sys.executable, "-B", "-c", program, service], text=True, timeout=10
            ).strip()

        self.assertIsNone(ring.get_password(service, "oauth"))
        try:
            for value in ("first", "replacement"):
                ring.set_password(service, "oauth", value)
                self.assertEqual(read(), value)
        finally:
            ring.delete_password(service, "oauth")
        self.assertEqual(read(), "None")


class InstallationDefaultsTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        for context in (patch.dict(os.environ), patch.object(sys, "prefix", temp.name)):
            context.start()
            self.addCleanup(context.stop)
        for name in ("BGP_OAUTH_ISSUER", "BGP_API_BASE_URL", "BGP_API_KEY"):
            os.environ.pop(name, None)
        oauth._installation_defaults.cache_clear()
        self.addCleanup(oauth._installation_defaults.cache_clear)
        self.path = Path(temp.name) / "etc" / "pybgproutesapi" / "oauth.json"
        self.path.parent.mkdir(parents=True)

    def test_default_and_custom_remote_servers(self):
        default = oauth._Client()
        self.assertEqual(default.resource, "https://api.bgproutes.io")
        self.assertEqual(default.issuer, "https://oauth.bgproutes.io")
        os.environ["BGP_API_BASE_URL"] = "https://api.example.org/"
        custom = oauth._Client()
        self.assertEqual(custom.resource, "https://api.example.org")
        self.assertEqual(custom.issuer, default.issuer)
        self.assertNotEqual(custom.store.service, default.store.service)

    def test_profile_only_affects_oauth_and_allows_overrides(self):
        settings = {"issuer": "https://issuer.example.org", "api_base_url": "http://127.0.0.1:8080"}
        self.path.write_text(json.dumps(settings))
        client = oauth._Client()
        self.assertEqual(client.issuer, settings["issuer"])
        self.assertEqual(client.resource, settings["api_base_url"])
        self.assertEqual(oauth.api_url(api_key=True), "https://api.bgproutes.io")
        os.environ["BGP_OAUTH_ISSUER"] = "https://another.example.org/"
        os.environ["BGP_API_BASE_URL"] = "https://api.example.org/"
        self.assertEqual(oauth._Client().issuer, "https://another.example.org")
        self.assertEqual(oauth.api_url(api_key=True), "https://api.example.org")
        self.assertEqual(oauth.api_url(), "https://api.example.org")
        self.assertEqual(
            oauth._Client("https://explicit.example.org").resource, "https://explicit.example.org"
        )

    def test_invalid_profiles_do_not_silently_select_production(self):
        for value in (
            "bad json",
            "{}",
            '{"issuer":"https://id.example","api_base_url":"http://api.example"}',
        ):
            with self.subTest(value=value), self.assertRaises(OAuthError):
                self.path.write_text(value)
                oauth._Client()
        self.assertEqual(oauth.api_url(api_key=True), "https://api.bgproutes.io")
