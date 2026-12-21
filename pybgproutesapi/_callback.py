"""Short-lived loopback redirect for the native application's PKCE flow."""

import secrets
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qsl, urlsplit

from .utils.errors import OAuthError


class _Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        # The request line contains a one-time code and state.
        pass

    def _reply(self, status, message):
        self.send_response(status)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy", "no-referrer")
        self.end_headers()
        self.wfile.write(message.encode())

    def do_GET(self):
        try:
            url = urlsplit(self.path)
            pairs = parse_qsl(url.query, keep_blank_values=True, max_num_fields=16)
        except ValueError:
            return self._reply(400, "Invalid callback.")
        params = dict(pairs)
        if (
            url.scheme
            or url.netloc
            or url.path != "/callback"
            or url.fragment
            or self.headers.get_all("Host") != [self.server.host]
            or len(params) != len(pairs)
            or not secrets.compare_digest(
                params.get("state", "").encode(), self.server.state.encode()
            )
        ):
            return self._reply(400, "Invalid callback. Return to the original login page.")
        self.server.result = params
        self._reply(200, "Authorization response received. Return to your terminal to finish.")


class CallbackServer(HTTPServer):
    allow_reuse_address = False

    def __init__(self, port: int = 0):
        super().__init__(("127.0.0.1", port), _Handler)
        self.host = f"127.0.0.1:{self.server_port}"
        self.redirect_uri = f"http://{self.host}/callback"
        self.state = secrets.token_urlsafe(32)
        self.result = None

    def get_request(self):
        conn, address = super().get_request()
        conn.settimeout(2)
        return conn, address

    def receive(self, url: str, issuer: str, *, open_browser: bool, timeout: int) -> str:
        try:
            opened = open_browser and webbrowser.open(url)
        except webbrowser.Error:
            opened = False
        if not opened:
            print("Open this URL in a browser on this computer:", url, sep="\n", flush=True)
        deadline = time.monotonic() + timeout
        while self.result is None:
            self.timeout = deadline - time.monotonic()
            if self.timeout <= 0:
                raise OAuthError("Login timed out. Run 'bgproutes login' again.")
            self.handle_request()

        if self.result.get("iss") != issuer:
            raise OAuthError("Login failed. The callback issuer did not match.")
        if self.result.get("error") == "invalid_target":
            raise OAuthError("This issuer does not authorize the requested Data API resource.")
        if "error" in self.result or not self.result.get("code"):
            raise OAuthError("Authorization was denied or the callback did not contain a code.")
        return self.result["code"]
