# pybgproutesapi

**`pybgproutesapi`** is a lightweight Python client for the [bgproutes.io API](https://bgproutes.io/data_api).  
It provides convenient functions to query BGP vantage points, updates, and RIB snapshots directly from Python, without needing to manually build HTTP requests.

## Installation

Use Python 3.10 or later and Git. The client only requires `requests`,
which pip installs automatically. If you [use an API key directly](#api-key),
this is the only installation step.

```bash
python3 -m venv .bgproutes-venv
. .bgproutes-venv/bin/activate
git clone https://github.com/bgproutes-io/pybgproutesapi.git
python -m pip install ./pybgproutesapi
```

## Authentication

We recommend [OAuth](#oauth) so you can run queries without copying your API
key into a script or shell. You can also [use an API key directly](#api-key).
Both methods work with the same [Python code](#quickstart).

### OAuth

OAuth requires the optional [bgproutes-auth](https://github.com/bgproutes-io/auth)
package. With SSH access to the repository, install it in the same virtual
environment as `pybgproutesapi`. You can add it later without reinstalling
the client.

```bash
git clone git@github.com:bgproutes-io/auth.git
python -m pip install ./auth
python -m pip check
```

Sign in on the machine that runs your Python script. Select your API key
in [Personal Explorer](https://personal.bgproutes.io). The client stores OAuth
tokens in the OS keyring and refreshes them automatically.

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

### API key

Direct API key access works without `bgproutes-auth`, OAuth login or an OS
keyring. Create a key in [Personal Explorer](https://personal.bgproutes.io)
and set `BGP_API_KEY` in the shell where you run your script.

```bash
export BGP_API_KEY="your-api-key"
```

In Bash, you can also enter the key privately to keep it out of shell history.

```bash
read -rs -p "Data API key: " BGP_API_KEY
echo
export BGP_API_KEY
```

You can also pass a key directly to any endpoint function.

```python
from getpass import getpass
from pybgproutesapi import vantage_points

points = vantage_points(vp_asns=[16276], api_key=getpass("Data API key: "))
```

The client checks `api_key=` first, then `BGP_API_KEY`. If neither supplies
a key, it uses your saved OAuth login when `bgproutes-auth` is installed.
If a key is rejected, the client does not retry with another credential.

## Quickstart

After signing in with OAuth or setting `BGP_API_KEY`, list the vantage
points for AS16276.

```python
from pybgproutesapi import vantage_points

for vp in vantage_points(vp_asns=[16276]):
    print(vp.peering_protocol, vp.unique_id, vp.ip, vp.asn)
```

### Optional OAuth login in Python

After [installing bgproutes-auth](#oauth), run [this example](examples/auto_login.py)
with `python examples/auto_login.py`
to list vantage points for AS16276 without signing in from the CLI first.
Leave `BGP_API_KEY` unset so the client uses OAuth.

```python
from bgproutes_auth import auto_login
from pybgproutesapi import vantage_points

with auto_login():
    points = vantage_points(vp_asns=[16276])

print(f"Vantage points for AS16276: {len(points)}")
for vp in points:
    print(vp.peering_protocol, vp.unique_id, vp.ip, vp.asn)
```

If you already have a valid login, the query runs immediately. Otherwise,
`auto_login()` prints a link and a code. Open the link, confirm the code
and approve access. The script then runs the query and prints the results.

`pybgproutesapi.login()` follows the same desktop and SSH behavior as the
CLI. Use `pybgproutesapi.login(open_browser=False)` or
`pybgproutesapi.login(device=True)` for a manual prompt,
`pybgproutesapi.status()` to check your login and `pybgproutesapi.logout()`
to sign out.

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

## 🚦 Rate Limiting

The Data API tracks request count, total server execution time and data volume
over a rolling one-hour window for each API key. The same limits apply whether
you sign in with OAuth or use the key directly. Run one query at a time per key.
Requests that exceed a limit receive `429 Too Many Requests`.

In addition to these per-key limits, some endpoints restrict how you can
combine query parameters. For example, the limits for `rib()` depend on the
number of vantage points and the prefix filters you use.

- Without a prefix filter, you can query up to 10 vantage points at a time.
- For more than 10 vantage points, supply `prefix_exact_match` or `prefix_filter`.
  In this case, `prefix_exact_match` accepts up to 10 prefixes.

For 25 unfiltered RIBs, you need at least three requests. Large RIBs may
require [smaller batches](#query-timeouts) to finish in time.

For endpoint restrictions, open **How to use the data → Data API** in
[Personal Explorer](https://personal.bgproutes.io/dashboard) and select the
endpoint. To check your key’s limits, open **Your API keys → Data API keys**.

## Monitoring usage

By default, `vantage_points()`, `updates()` and `rib()` return only the
requested data (`details=False`). Set `details=True` to see how much server
time each request uses and how much data it returns.

```python
from pybgproutesapi import vantage_points

result = vantage_points(vp_asns=[16276], details=True)

print(f"Vantage points: {len(result['data'])}")
print(f"Server execution time: {result['seconds']} seconds")
print(f"Response data: {result['bytes']:,} bytes")
```

`result["data"]` contains the same data you would get with `details=False`.
The `bytes` field counts the serialized size of `data` and `info` (when present).
To estimate usage, count requests and sum `seconds` and `bytes` across all jobs
that used the same key in the last 60 minutes.

## Query timeouts

Queries typically time out after **60 seconds**. If a batch times out, keep
the completed results and split the failed batch in half. Use
[`details=True`](#monitoring-usage) to check how long each smaller request takes.

- **RIB snapshots** — For large, unfiltered RIBs, start with one vantage point
  per request. Use the same UTC `date` for every batch so the snapshots align.
- **Updates** — Query fewer vantage points or shorten the time window.
  Both endpoints of the time range are inclusive. To avoid duplicates, split
  an hour into `12:00:00`–`12:29:59` and `12:30:00`–`12:59:59` UTC.
- **Counts** — Split at a bucket boundary and keep `interval_time` fixed.
  Since `count()` excludes `end_date`, use it as the next request’s `start_date`.

If a retry returns HTTP `429`, read the `RateLimitError` message. Wait if the
previous query is still running or your hourly allowance is exhausted. If the
query exceeds an endpoint limit, reduce its scope before retrying.

## 📌 Query tips

- Prefer `prefix_exact_match` and `aspath_exact_match` when you know the exact
  prefixes or paths. Use `prefix_filter` for prefix ranges and `aspath_regexp`
  for path patterns.
- Set `return_count=True` in `updates()` or `rib()` when you only need totals.
- To check which prefixes a vantage point sees, set `return_aspath=False`
  and `return_community=False` in `rib()` to reduce the response size.

For more examples, open **How to use the data → Data API → Filtering Logic**
in [Personal Explorer](https://personal.bgproutes.io/dashboard).

## Contact

For bug reports or feature requests, feel free to open an issue or submit a pull request.

For all other inquiries, contact us at:

📧 `contact@bgproutes.io`


## 📝 License

GPLv3


## Family-aware reads

Use the keyword arguments `data_afi` and `data_safi` to select a family on an
internal API instance. Existing positional arguments remain available. For
example, `api.rib(vp, date, data_safi=128, label_filter=[16000])` selects L3VPN
routes. Structured filters, such as `nlri_exact_match` and
`flow_component_filter`, are sent as JSON POST fields.

The server selects its operating mode. A public instance accepts unicast
(SAFI 1) and returns the legacy response. Internal responses follow the
reader's family-specific format. Vantage point objects expose the per-family
sizes through `rib_sizes` when the server includes them.
