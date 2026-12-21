# OAuth sign-in for Python

Use OAuth to run ordinary `pybgproutesapi` scripts on your computer without
copying a historical API key into the script. Your browser handles account
sign-in and key selection.

**Deployment status.** This branch implements the Python client. It requires a
matching authorization server and a Data API that accepts bearer tokens. The
existing ChatGPT MCP connection authorizes `https://bgproutes.io/mcp` only.
It cannot sign in this Python client. Keep using `BGP_API_KEY` until your
deployment supports Data API authorization.

## Sign in and run a script

Install from this checkout in a virtual environment using Python 3.10 or later.
Run the commands on the computer where you will run Python.

```bash
python -m pip install .
unset BGP_API_KEY
bgproutes login
bgproutes status
```

In the browser, sign in, select the historical key to use for your queries,
and approve access. Wait for the terminal to confirm sign-in. The browser
redirects to a temporary listener on `127.0.0.1` using an available port. The
listener closes after the callback or a five-minute timeout.

Save this as `ovh.py` and run `python ovh.py` in the same environment.

```python
from pybgproutesapi import vantage_points

for vp in vantage_points(vp_asns=[16276]):
    print(vp.peering_protocol, vp.unique_id, vp.ip, vp.asn)
```

This lists ready vantage points whose own ASN is 16276. To query peers
reported by OVH's BMP routers, use `bmp_parent_asns=[16276]` with
`peering_protocol="bmp"`. For reproducible snapshots, also pass a fixed
`date` in UTC. The script can be shared without the login.

## Manage a login

| Command | Behavior |
|---|---|
| `bgproutes login` | Opens the system browser and saves the authorization for this issuer and Data API origin. |
| `bgproutes login --no-browser` | Prints the authorization URL. Open it on the machine running the client. Keep the terminal open. |
| `bgproutes login --port 18765` | Uses a fixed local callback port when needed. The default is an available ephemeral port. |
| `bgproutes status` | Reads local state without contacting the server or printing tokens. It cannot detect remote revocation. |
| `bgproutes logout` | Requests revocation and clears the local credentials. If the server is unreachable, the command reports that revocation could not be confirmed. |

Use `python -m pybgproutesapi` in place of `bgproutes` if the executable is
outside your shell's search path. To switch keys, log out before signing in
again. Logging out of this client leaves other clients' grants alone.

In a local Python session or notebook, the equivalent calls are
`pybgproutesapi.login(open_browser=True, port=0, timeout=300)`,
`pybgproutesapi.status()` and `pybgproutesapi.logout()`. The timeout is in
seconds. Login and logout return no credentials.

## Credential selection and storage

1. A supplied `api_key=` takes precedence. An explicitly empty key is rejected.
2. Otherwise a nonempty `BGP_API_KEY` is used.
3. Otherwise the client looks up the OAuth login for the exact issuer and API
   origin. Changing either requires a separate login.

API keys use `x-api-key`. OAuth uses `Authorization: Bearer`. Both GET and POST
use the same selection rules. The client refuses redirects and never falls
back to another credential after a rejected request.

The OS keyring stores the public client ID, access token, refresh token when
issued, and expiry time. Supported backends include macOS Keychain, Windows
Credential Manager, Linux Secret Service and KWallet. The client never saves
the original API key or falls back to a plaintext token file. A lock file
under the user cache directory coordinates refresh across processes and holds
no tokens. Only run trusted programs under an account that can access your
keyring.

The client refreshes a token when a request occurs within 30 seconds of expiry.
It retries an unauthorized (HTTP 401) OAuth request at most once after checking
the saved token and refreshing when needed. It does not retry a 403 or 429.
A revoked refresh grant clears the local login. Run `bgproutes login` again
if authorization has expired. On servers without a keyring, use an API key
through a secret manager or `BGP_API_KEY`.

## Test deployments

The defaults are `https://oauth.bgproutes.io` for `BGP_OAUTH_ISSUER` and
`https://api.bgproutes.io` for `BGP_API_BASE_URL`. Set both variables before
login and keep them set for queries, status and logout. Only use origins
you trust. Use HTTPS except for local tests on literal `127.0.0.1`.

For example, once the test issuer and Data API support this resource, a
client running on the same host as the test API can use the following.

```bash
export BGP_OAUTH_ISSUER=https://test.bgproutes.io
export BGP_API_BASE_URL=http://127.0.0.1:10506
unset BGP_API_KEY
bgproutes login
python ovh.py
bgproutes logout
```

For a laptop, forward the API port first if it only listens on a remote
server's loopback interface. Keep the browser and Python on the laptop.
Use the same origin that the issuer has configured for the Data API.

## Sign in over SSH

If you see `No supported OS keyring`, the client stopped before contacting the
issuer. The Python `keyring` package needs a working credential service. The
simplest option is to run Python and the browser on your laptop and forward
the Data API port if necessary.

If Python runs on a remote Linux host, keep the browser on your laptop and
forward the callback to the remote CLI. Start the SSH session on the laptop.

```bash
ssh -L 127.0.0.1:18765:127.0.0.1:18765 user@host
```

On the server, activate your virtual environment and configure the issuer and
Data API origin. If you have no desktop keyring, follow the
[headless Linux instructions for Secret Service](https://keyring.readthedocs.io/en/latest/#using-keyring-on-headless-linux-systems)
to start a D-Bus session and unlock GNOME Keyring. Keep the following commands
and your Python scripts in that same session.

```bash
unset BGP_API_KEY
bgproutes status
bgproutes login --no-browser --port 18765
```

Open the printed URL on the laptop while the command is waiting. The tunnel
carries the browser redirect to the server's loopback listener. The
`--no-browser` option only changes how the URL opens. It still requires a
keyring. Run `bgproutes logout` before closing a temporary keyring session.
Discarding the local tokens alone leaves the remote grant active.

## Server contract

- The client reads `/.well-known/oauth-authorization-server` from the issuer.
  It requires matching issuer metadata and same-origin authorization,
  registration, token and revocation endpoints.
- Each login registers a public client with its exact loopback redirect URI,
  `token_endpoint_auth_method=none` and the authorization code and refresh
  token grants. No shared client secret is needed.
- The client uses S256 PKCE, a random state and the `bgp:read` scope. The
  authorization response must return matching `state` and `iss` values.
- Authorization, code exchange and refresh use the Data API origin as
  `resource`, without a trailing slash or `/v1`. The client expects a bearer
  token with a positive integer `expires_in` in seconds. A new refresh token
  replaces the previous one.
- The Data API must validate the token for its own audience, resolve the
  active key selected during consent and apply that key's limits and logging.
  An `invalid_target` error means the issuer does not accept the requested
  Data API resource. Register that resource on the server before testing.

Run `python -m unittest discover -s tests -v` from the checkout to exercise
the client locally. The tests use loopback HTTP servers and an in-memory
keyring. They do not require a live account.
