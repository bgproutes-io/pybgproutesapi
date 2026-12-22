# pybgproutesapi

**`pybgproutesapi`** is a lightweight Python client for the [bgproutes.io API](https://bgproutes.io/data_api).  
It provides convenient functions to query BGP vantage points, updates, and RIB snapshots directly from Python, without needing to manually build HTTP requests.

## Installation

Install the published client from PyPI using Python 3.10 or later.

```bash
python -m pip install pybgproutesapi
```

The PyPI release (0.1.5) supports [API keys](#api-key). To try [OAuth](#oauth),
use the `oauth` branch. Until `bgproutes-auth` is published, [install it from
source](https://github.com/bgproutes-io/auth#install) in the same environment.
Then run `python -m pip install .` from the root of the `pybgproutesapi` checkout.

## Authentication

Choose either **an API key** or **OAuth**. Both work with the same
[Python code](#quickstart). The client checks the `api_key=` argument first,
then `BGP_API_KEY`, then your saved OAuth login. A rejected key never causes
the client to switch to another credential.

### API key

Existing scripts that use `BGP_API_KEY` keep working without an OAuth login
or an OS keyring. Create a historical key in
[Your API keys](https://personal.bgproutes.io) and export it in the shell
where you run your script.

```bash
export BGP_API_KEY="your-api-key"
```

In Bash, you can also enter the key privately to keep it out of shell history.

```bash
read -rs -p "Data API key: " BGP_API_KEY
echo
export BGP_API_KEY
```

### OAuth

Sign in on the machine that runs your Python script. You select a historical
API key in the personal dashboard. The client stores OAuth tokens in the OS
keyring and refreshes them automatically. Your script never needs the original key.

The default issuer is `https://oauth.bgproutes.io` and the default Data API is
`https://api.bgproutes.io`. **For the test deployment only**, set both URLs
before signing in and keep them set for queries, status and logout.

```bash
export BGP_OAUTH_ISSUER=https://test.bgproutes.io
export BGP_API_BASE_URL=https://test.bgproutes.io:10506
```

To use OAuth, omit `api_key=` from your calls and clear any API key override
in the current shell.

```bash
unset BGP_API_KEY
bgproutes login
bgproutes status -v
```

On a desktop, the browser opens automatically. Over SSH, open the printed
link on a laptop or phone. Confirm that the code matches your terminal,
sign in and approve the selected key. Keep the terminal open until sign-in
finishes. Device login needs no SSH tunnel or callback port.

| Command | What it does |
| --- | --- |
| `bgproutes login --device` or `bgproutes login --no-browser` | Prints the link and code without opening a browser. |
| `bgproutes status` | Shows the local login state and selected key excerpt. |
| `bgproutes status -v` | Adds the account email, hourly key limits, issuer, authorized APIs and expiration times. |
| `bgproutes status --refresh` | Renews tokens and retrieves current account and key details. |
| `bgproutes logout` | Clears the local login and requests revocation for all services in that grant. |

`status` and `status -v` work offline. To select a different
key, run `bgproutes login` again. You can use `python -m pybgproutesapi` in
place of `bgproutes`.

<details>
<summary>OAuth configuration and other login options</summary>

The issuer must authorize the exact Data API origin, including its port.
Omit `/v1` from `BGP_API_BASE_URL` because the client adds it. A different
origin needs its own login. Environment variables override the
[installation profile](https://github.com/bgproutes-io/auth#configuration)
in `etc/bgproutes_auth/oauth.json` under the Python environment.

On headless Linux the client can use your kernel keyring across SSH
sessions. Sign in again after a reboot or keyring expiry. See
[credential storage](https://github.com/bgproutes-io/auth#credentials-and-service-authorization)
for supported keyrings.

For issuers that support Data API authorization codes with a local callback,
use `bgproutes login --pkce` or `pybgproutesapi.login(device=False)`. The
`--port` option also selects this flow. The test Data API uses device login.

For AS Explorer and Events, use `bgproutes_auth.get_session("as-explorer")`
or `bgproutes_auth.get_session("events")` if you approved those services.

</details>

## Quickstart

After setting `BGP_API_KEY` or signing in with OAuth, list the vantage
points for AS16276 with the same Python code.

```python
from pybgproutesapi import vantage_points

for vp in vantage_points(vp_asns=[16276]):
    print(vp.peering_protocol, vp.unique_id, vp.ip, vp.asn)
```

### Optional OAuth login in Python

`pybgproutesapi.login()` follows the same desktop and SSH behavior as the
CLI. Use `pybgproutesapi.login(open_browser=False)` or
`pybgproutesapi.login(device=True)` for a manual prompt,
`pybgproutesapi.status()` to check your login and `pybgproutesapi.logout()`
to sign out.

Queries normally raise `pybgproutesapi.OAuthError` when credentials are
missing. To let a local application pause for approval before its first
request, wrap the query in `auto_login()`.

```python
from bgproutes_auth import auto_login
from pybgproutesapi import vantage_points

with auto_login():
    points = vantage_points(vp_asns=[16276])
```

The client reuses a valid login. If approval is needed, it prints a link and
code. Open the link and keep Python running until approval completes. A rejected
API request never starts a new login. Applications can supply
[`auto_login(on_prompt=show_login)`](https://github.com/bgproutes-io/auth#sign-in-during-a-local-query)
to display the prompt privately.

## Batch updates and RIB snapshots

```python
from pybgproutesapi import vantage_points, updates, rib, format_updates_response, format_rib_response, chunked, merge_responses
from datetime import datetime, timedelta

# Use current day minus one day
yesterday = datetime.utcnow() - timedelta(days=1)
start_time = yesterday.replace(hour=20, minute=0, second=0, microsecond=0)
end_time = yesterday.replace(hour=21, minute=0, second=0, microsecond=0)
rib_time = yesterday.replace(hour=22, minute=0, second=0, microsecond=0)

# Format in ISO 8601
start_date_str = start_time.strftime("%Y-%m-%dT%H:%M:%S")
end_date_str = end_time.strftime("%Y-%m-%dT%H:%M:%S")
rib_date_str = rib_time.strftime("%Y-%m-%dT%H:%M:%S")

# Get vantage points in FR or US from RIS or PCH
vps = vantage_points(
    sources=["ris", "pch"],
    countries=["FR", "CH"],
    date=start_date_str,
    date_end=end_date_str
)

print (f'A total of {len(vps)} VPs have been found.')

# --- UPDATES: run by batches of 10 VPs ------------------------------------
updates_merged = {"bgp": {}, "bmp": {}}
for batch in chunked(vps, 10):
    resp = updates(
        batch,
        start_date=start_date_str,
        end_date=end_date_str,
        aspath_regexp=" 6830 "
    )
    updates_merged = merge_responses(updates_merged, resp)

print(format_updates_response(updates_merged))

# --- RIB: run by batches of 10 VPs ----------------------------------------
rib_merged = {"bgp": {}, "bmp": {}}
for batch in chunked(vps, 10):
    resp = rib(
        batch,
        date=rib_date_str,
        return_community=False,
        prefix_filter=[('<<', '8.0.0.0/8')]
    )
    rib_merged = merge_responses(rib_merged, resp)

print(format_rib_response(rib_merged))

```

## 📘 API endpoints

This library wraps the public Data API endpoints listed below:

| Function          | API Endpoint       | Description                            |
|-------------------|--------------------|----------------------------------------|
| `vantage_points()`| `/vantage_points`  | List and filter vantage point metadata |
| `routers()`       | `/routers`         | List routers and their vantage points |
| `updates()`       | `/updates`         | Query BGP updates                      |
| `rib()`           | `/rib`             | Retrieve RIB entries at a given time   |
| `topology()`      | `/topology`        | Retrieve the AS-level topology         |
| `count()`         | `/count`           | Count BGP/BMP updates in time buckets  |

Each function supports the full range of query parameters provided by the API and returns the `data` portion of the API response by default.  
For detailed parameter descriptions, usage examples, and advanced options, refer to the official [API documentation](https://bgproutes.io/data_api).

## List Format

The Python client accepts lists or comma-separated strings for filters such as `prefix_exact_match`, `aspath_exact_match`, `as_to_ignore`, `rov_status_filter`, and `aspa_status_filter`. Use a single string for `bmp_feed_type`. For `prefix_filter`, pass a list of operator/prefix pairs or its comma-separated form.

See the [Python client reference](docs/public_api_client_documentation.md) and [examples](docs/public_api_client_examples.md) for parameter defaults and response formats.

## Date Format

All date parameters must be provided in **ISO 8601** format and in **UTC**:

```
YYYY-MM-DDTHH:MM:SS
```

For example: `2025-05-10T12:10:05`
There is only one exception for the `topology` (see documentation for further details).

# 🚦 Rate Limiting

Both authentication methods count toward the same limits for the selected key.
Check [Your API keys](https://personal.bgproutes.io) for your limits, or run
`bgproutes status -v` for the key selected through OAuth. The default limits are

- 1,000 requests per hour
- 5 minutes of server execution time per hour
- 100 MB of data transferred per hour
- One concurrent query per key

Requests exceeding these limits will be rejected with status code `429 Too Many Requests`.

For the `rib` function, there are limits on the number of queried vantage points and prefixes to prevent excessive resource usage.  
In particular, retrieving full RIBs from all vantage points can consume significant bandwidth and server time.

To manage this, the following rules apply:
- If you query more than 10 prefixes, you are limited to a maximum of 10 vantage points.
- Conversely, if you query more than 10 vantage points, you are limited to a maximum of 10 exact-match prefixes.

To help you manage your usage, the `vantage_points`, `updates`, and `rib` functions include a `details` parameter.  
By default, it is set to `False`, returning only the requested data.  
If set to `True`, the response will also include metadata such as server execution time and the size of the downloaded response in bytes.  
This information can help you monitor your usage and optimize your queries to stay within your rate limits.

#### Example with details set to True.

```python
result = vantage_points(
    sources=["bgproutes.io"],
    countries=["FR"],
    details=True
)
```

`result` is a dictionary with three keys:
- `seconds`: the execution time of the request on our server
- `bytes`: the number of bytes transferred
- `data`: the parsed vantage-point objects

With `details=False`, only the content of `data` would be returned.

## 📌 Advices

- Use `prefix_filter` and `aspath_regexp` to narrow down results efficiently
- Setting `return_count=True` can significantly improve performance when you just want totals

For more details, visit the full [bgproutes.io API Documentation](https://api.bgproutes.io).

## Contact

For bug reports or feature requests, feel free to open an issue or submit a pull request.

For all other inquiries, contact us at:

📧 `contact@bgproutes.io`


## 📝 License

GPLv3
