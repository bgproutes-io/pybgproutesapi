# OAuth for the Data API

`pybgproutesapi` requires the standalone `bgproutes-auth` package for local
authentication. The same login can authorize other bgproutes.io services.
This package provides the Data API wrappers.

## Install the OAuth branch

Use Python 3.10 or later in the environment that runs your script.
`pybgproutesapi` declares `bgproutes-auth` as a dependency. Until
`bgproutes-auth` is on PyPI, install it once with `python -m pip install ./auth`
from the parent directory of the [auth checkout](https://github.com/bgproutes-io/auth).

With the `oauth` branch checked out, run this from the directory containing
the `pybgproutesapi` repository.

```bash
python -m pip install ./pybgproutesapi
```

## Sign in

```bash
bgproutes login
```

Device login prints a link and a short code. On a desktop it also opens the
approval page in your browser. Over SSH or if the browser doesn't open,
follow the link on your laptop or phone. Confirm the code, sign in, review
the requested services and choose a historical key. Keep the terminal open
until it reports success. No helper shell or callback port is required.

Use `bgproutes login --no-browser` or `bgproutes login --device` to open the
link yourself. In Python, `pybgproutesapi.login()` follows the same default
as the CLI. Use `pybgproutesapi.login(open_browser=False)` or
`pybgproutesapi.login(device=True)` for a manual prompt.

```python
from pybgproutesapi import vantage_points

for vp in vantage_points(vp_asns=[16276]):
    print(vp.peering_protocol, vp.unique_id, vp.ip, vp.asn)
```

`bgproutes status` checks the local session and shows the dashboard key excerpt
when available. Use `bgproutes status -v` for the account email, the selected
OAuth key's hourly limits (requests, MB transferred and seconds of execution),
the issuer, authorized APIs and expiration times. Both commands work offline.
Use `bgproutes status --refresh` to renew the tokens and fetch current limits
or fill in missing details for an older login.
`bgproutes logout` revokes the login.
The Python functions `pybgproutesapi.status()` and `pybgproutesapi.logout()`
and the CLI `python -m pybgproutesapi` use the shared implementation.
For an issuer that supports Data API authorization codes with a local
callback, use `bgproutes login --pkce` or `pybgproutesapi.login(device=False)`.
The `--port` option also selects the callback flow.

## Sign in during a query

With `bgproutes_auth.auto_login()`, a local application can start
sign-in automatically when it needs credentials. This also works without
running `bgproutes login` first.

```python
from bgproutes_auth import auto_login
from pybgproutesapi import vantage_points

with auto_login():
    points = vantage_points(vp_asns=[16276])
```

Keep Python running while the user confirms the displayed code and approves
a key in the browser. The query then continues. The application can supply
`auto_login(on_prompt=show_login)` to present the prompt privately through
its own UI. See the shared package README for the callback fields.

## Select the Data API

The default is `https://api.bgproutes.io`. Set `BGP_API_BASE_URL` before
login to select a different origin, without the `/v1` suffix. Set
`BGP_OAUTH_ISSUER` if the issuer differs from `https://oauth.bgproutes.io`.
Keep these settings for queries and logout. The issuer must authorize that
exact API origin. The test installation can supply defaults in
`etc/bgproutes_auth/oauth.json` under the Python environment. The client
also checks the previous `etc/bgproutes_oauth/oauth.json` and
`etc/pybgproutesapi/oauth.json` locations if the new file is absent.

To try the bgproutes.io test deployment, run these commands in the same
shell as your script.

```bash
export BGP_OAUTH_ISSUER=https://test.bgproutes.io
export BGP_API_BASE_URL=https://test.bgproutes.io:10506
unset BGP_API_KEY
bgproutes login
bgproutes status -v
```

An explicit `api_key=` has priority over `BGP_API_KEY`, followed by the
OAuth session. Use `unset BGP_API_KEY` if needed. Queries only start a login
inside `auto_login()`. A rejected API request never triggers a switch to another identity.
Tokens are stored in the OS keyring and refreshed automatically.

For AS Explorer and Events, use `bgproutes_auth.get_session("as-explorer")`
and `bgproutes_auth.get_session("events")` directly. The shared package
requires a local login and documents optional per-service authorization, configuration
and token storage in its README.
