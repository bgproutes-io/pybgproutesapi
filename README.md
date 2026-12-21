# pybgproutesapi

**`pybgproutesapi`** is a lightweight Python client for the [bgproutes.io API](https://bgproutes.io/data_api).  
It provides convenient functions to query BGP vantage points, updates, and RIB snapshots directly from Python, without needing to manually build HTTP requests.

## Installation

Use Python 3.10 or later. This branch depends on the standalone
`bgproutes_oauth` package. With the local checkouts side by side, run the
following from the directory containing them.

```bash
python -m pip install ./pyutils ./auth ./pybgproutesapi-oauth
```

If the dependencies are already installed, run `python -m pip install .`
from this checkout.

## Sign in

The shared `bgproutes_oauth` package supplies the CLI and the local login.
All authentication methods work with the same Python scripts.

### OAuth on a remote server

Run this on the machine where your Python script will run.

```bash
bgproutes login --device
```

Open the printed URL on a phone or laptop and enter the code from your
terminal. Sign in, select your historical API key and approve. You can now
run your script. Use `bgproutes status` to check your login and
`bgproutes logout` to revoke it.

On headless Linux, the client can use the kernel keyring across SSH sessions
without a desktop or a helper shell. The Data API defaults to
`https://api.bgproutes.io`. To use another deployment, set `BGP_API_BASE_URL`
before login and keep it set for your script. The issuer must support device
login for that API. See the [OAuth guide](docs/oauth.md) for deployment
settings and credential storage.

### OAuth on a personal computer

This requires a deployment that supports Data API authorization codes with
PKCE. For the device-enabled test deployment use `bgproutes login --device`.

```bash
bgproutes login
bgproutes status
```

In the browser, sign in, select your historical API key and approve access.
The client saves tokens in your OS keyring and refreshes them automatically.
Use `bgproutes logout` to revoke the grant and clear the saved login.
See the [OAuth guide](docs/oauth.md) for test deployments and troubleshooting.

### API key

For existing deployments, CI and machines without an OS keyring, create a
historical key in [Your API keys](https://personal.bgproutes.io) and supply
it through `BGP_API_KEY`. For example, in Bash you can enter it without
recording the value in your shell history.

```bash
read -rs -p "Data API key: " BGP_API_KEY
export BGP_API_KEY
```

An explicit `api_key=` argument takes precedence over `BGP_API_KEY`, followed
by the saved OAuth login. Run `unset BGP_API_KEY` to use OAuth in that shell.

## Quickstart

```python
from pybgproutesapi import vantage_points

for vp in vantage_points(vp_asns=[16276]):
    print(vp.peering_protocol, vp.unique_id, vp.ip, vp.asn)
```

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

Each API key is subject to usage limits to ensure fair access for all users:
- **Maximum requests per hour:** 1000
- **Maximum total server execution time per hour:** 5 minute
- **Maximum data volume downloaded per hour:** 100MB
- **Maximum number of concurrent query**: 1 (only one request can be processed at a time per API key)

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
