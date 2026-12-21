# OAuth sign-in for Python

Use OAuth to run ordinary `pybgproutesapi` scripts on your computer without
copying a historical API key into the script. Your browser handles account
sign-in and key selection.

The issuer and Data API must support the same Data API resource. A ChatGPT
MCP connection authorizes `https://bgproutes.io/mcp` separately. The test
deployment supports Data API device login. Its browser callback grant is
reserved for MCP clients.

## Sign in with a device code

Once the package is installed, run this command on the machine where your
Python script will execute. For a different deployment, see
[Select the Data API](#select-the-data-api).

```bash
bgproutes login --device
```

1. Keep the terminal open. Open the displayed verification URL on your phone
   or laptop and check that its domain is the issuer you intended to use.
2. Enter the eight characters from your own terminal. The test deployment
   accepts them with or without the hyphen for ten minutes. Never enter a
   code sent by someone else.
3. Sign in, choose one of your active historical keys and review its hourly
   limits. Click **Allow read-only access** or **Cancel**.
4. Wait for the terminal to report success, then run your normal Python
   script. Run `bgproutes logout` when you want to revoke this authorization.

This flow uses outbound HTTP requests only. No browser, incoming port or SSH
tunnel is required on the machine running Python. Device login also works on
desktops. The Python equivalent is `pybgproutesapi.login(device=True)`.

## Browser callback login

On an issuer supporting Data API authorization codes with PKCE, install from
this checkout in a virtual environment using Python 3.10 or later.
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

## Run a script

After either login, save this as `ovh.py` and run `python ovh.py` in the same environment.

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
| `bgproutes login --device` | Shows a verification URL and short code. Approve on another device. |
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
back to another credential after a rejected request. If you previously set
`BGP_API_KEY`, use `unset BGP_API_KEY` to let scripts use the saved login.

The OS keyring stores the public client ID, access token, refresh token when
issued, and expiry time. The client prefers macOS Keychain, Windows
Credential Manager, Linux Secret Service or KWallet. The client never saves
the original API key or falls back to a plaintext token file. A lock file
under the user cache directory coordinates refresh across processes and holds
no tokens. Only run trusted programs under an account that can access your
keyring.

On Linux without a supported desktop keyring, the client automatically uses
the [persistent kernel keyring](https://man7.org/linux/man-pages/man7/persistent-keyring.7.html)
through `libkeyutils.so.1`. Processes running as the same Linux user can reuse
the login across SSH sessions. The kernel keeps these credentials in memory.
After a reboot or the system's keyring inactivity timeout, sign in again.
If the kernel keyring is unavailable (for example, in a restricted container),
use a supported OS keyring or supply an API key through a secret manager.

The client refreshes a token when a request occurs within 30 seconds of expiry.
It retries an unauthorized (HTTP 401) OAuth request at most once after checking
the saved token and refreshing when needed. It does not retry a 403 or 429.
A revoked refresh grant clears the local login. Run `bgproutes login` again
if authorization has expired, adding `--device` for device login.

## Select the Data API

The client defaults to `https://api.bgproutes.io` for the Data API and
`https://oauth.bgproutes.io` for the issuer. The API can run on a different
machine from Python. To select a different remote API, set its HTTPS origin
before login. Omit the `/v1` path.

```bash
export BGP_API_BASE_URL=https://api.example.org
bgproutes login --device
```

Set `BGP_OAUTH_ISSUER` as well if your deployment uses a different issuer.
Keep the same settings for queries, status and logout. The issuer must
authorize the exact API origin and the API must accept that audience.
An explicit Python `base_url=` overrides `BGP_API_BASE_URL` for one query.
Changing origins requires a separate login. Only use origins you trust.

### Test deployments

For an isolated test installation, an administrator can put both OAuth
defaults in `etc/pybgproutesapi/oauth.json` under the Python environment's
`sys.prefix`. The following example is for a test API bound to the same
machine as the client.

```json
{
  "issuer": "https://test.bgproutes.io",
  "api_base_url": "http://127.0.0.1:10506"
}
```

This optional file contains no secrets. It lets the CLI and Python use the
same settings without shell exports. Environment variables take precedence.
Requests made with an API key ignore the file and use the explicit URL,
`BGP_API_BASE_URL` or the public Data API default. OAuth allows HTTP only
on the literal address `127.0.0.1`.

## Browser callback over SSH

For device login, skip this section. If the issuer supports only browser
callbacks, forward the callback to the remote CLI. Start SSH on the laptop.

```bash
ssh -L 127.0.0.1:18765:127.0.0.1:18765 user@host
```

On the server, run the CLI from your Python environment.

```bash
bgproutes login --no-browser --port 18765
```

Open the printed URL on the laptop while the command is waiting. The tunnel
carries the browser redirect to the server's loopback listener. The
`--no-browser` option only changes how the URL opens. Run `bgproutes logout`
when finished. Discarding the local tokens alone leaves the remote grant active.

## Server contract

- The client reads `/.well-known/oauth-authorization-server` from the issuer.
  It requires matching issuer metadata and same-origin authorization,
  registration, token and revocation endpoints.
- Device login uses the [OAuth device grant](https://www.rfc-editor.org/rfc/rfc8628.html)
  with public client ID `pybgproutesapi`, scope `bgp:read` and the Data API
  resource. The issuer advertises `device_authorization_endpoint`. The client
  shows only the same-issuer `/device` URL and human code, and polls the token
  endpoint using a separate secret device code. It obeys the server interval,
  backs off on timeouts and stops on denial or expiry.
- Browser login registers a public client with its exact loopback redirect URI,
  `token_endpoint_auth_method=none` and the authorization code and refresh
  token grants. No shared client secret is needed.
- Browser login uses S256 PKCE, a random state and the `bgp:read` scope. The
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
the client locally. The tests use loopback HTTP servers and fake credentials.
On supported Linux hosts one test creates and removes a randomly named
kernel keyring entry. No live account is required.
