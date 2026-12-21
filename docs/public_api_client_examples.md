# Public API Client Examples

Set `BGP_API_KEY` or [sign in with OAuth](oauth.md) on a supported Data API
deployment. These examples use the same credentials for GET and POST requests.
Leave both overrides as `None` to use the configured origin and credentials.

```python
from pybgproutesapi import count, rib, routers, topology, updates, vantage_points

BASE_URL = None
API_KEY = None
```

## Find BMP Vantage Points

```python
vps = vantage_points(
    vp_bmp_ids=[1],
    return_rib_history=True,
    return_rib_status=True,
    base_url=BASE_URL,
    api_key=API_KEY,
)
vp = vps[0]
print(vp.id, vp.ip, vp.bmp_feed_types)
print(vp.rib_history, vp.rib_status)
```

## List BMP Routers

```python
bmp_routers = routers(peering_protocol="bmp", base_url=BASE_URL, api_key=API_KEY)
print(len(bmp_routers["bmp"]))
```

## Count Updates

```python
counts = updates(
    vp,
    start_date="2026-06-24T18:20:00",
    end_date="2026-06-24T18:25:00",
    bmp_feed_type="bmp_adj_in_pre",
    return_count=True,
    base_url=BASE_URL,
    api_key=API_KEY,
)
print(counts["bmp"][str(vp.id)])
```

## Count RIB Entries

```python
route_count = rib(
    vp,
    date="2026-06-24T18:25:00",
    bmp_feed_type="bmp_adj_in_pre",
    return_count=True,
    base_url=BASE_URL,
    api_key=API_KEY,
)
print(route_count["bmp"][str(vp.id)])
```

## Build Topology

```python
graph = topology(
    vp,
    date="2026-06-24",
    bmp_feed_type="bmp_adj_in_pre",
    with_rib=True,
    base_url=BASE_URL,
    api_key=API_KEY,
)
print(len(graph["links"]))
```

## Count Updates in Five-Minute Buckets

```python
bucketed = count(
    vp,
    start_date="2026-06-24T18:20:00",
    end_date="2026-06-24T18:25:00",
    base_url=BASE_URL,
    api_key=API_KEY,
)
print(bucketed[0])
```
