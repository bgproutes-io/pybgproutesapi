# OAuth for the Data API

`pybgproutesapi` uses the standalone `bgproutes_oauth` package for local
authentication. The same login can authorize other bgproutes.io services.
This package provides the Data API wrappers.

## Sign in

Use the Python environment that runs your script. From the directory containing
the local source checkouts, install the packages together.

```bash
python -m pip install ./pyutils ./auth ./pybgproutesapi-oauth
bgproutes login --device
```

Open the URL from your terminal on your laptop or phone. Enter the code, sign
in, review the requested services and choose a historical key. The terminal
reports success once the credentials are stored. No helper shell is required.

```python
from pybgproutesapi import vantage_points

for vp in vantage_points(vp_asns=[16276]):
    print(vp.peering_protocol, vp.unique_id, vp.ip, vp.asn)
```

`bgproutes status` checks the local session. `bgproutes logout` revokes it.
Existing calls to `pybgproutesapi.login(device=True)`, `status()`, and
`logout()` use the shared implementation. `python -m pybgproutesapi` also
continues to work. Use `bgproutes login` for browser callback login on an
issuer that supports Data API authorization codes with PKCE.

## Select the Data API

The default is `https://api.bgproutes.io`. Set `BGP_API_BASE_URL` before
login to select a different origin, without the `/v1` suffix. Set
`BGP_OAUTH_ISSUER` if the issuer differs from `https://oauth.bgproutes.io`.
Keep these settings for queries and logout. The issuer must authorize that
exact API origin. The test installation can supply defaults in
`etc/bgproutes_oauth/oauth.json` under the Python environment. Existing
`etc/pybgproutesapi/oauth.json` files are still supported.

An explicit `api_key=` has priority over `BGP_API_KEY`, followed by the
OAuth session. Use `unset BGP_API_KEY` if needed. No login is started by
a query. A rejected credential never triggers a switch to another identity.
Tokens are stored in the OS keyring and refreshed automatically.

For AS Explorer and Events, use `bgproutes_oauth.get_session("as-explorer")`
and `bgproutes_oauth.get_session("events")` directly. The shared package
requires a local login and documents optional per-service authorization, configuration
and token storage in its README.
