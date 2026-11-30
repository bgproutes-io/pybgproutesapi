# Public API Client Examples

```python
from pybgproutesapi import vantage_points, updates, rib, topology, count

BASE_URL = "https://api.bgproutes.io"
API_KEY = None  # or set BGP_API_KEY in the environment
```

## Find BMP Vantage Points

```python
vps = vantage_points(
    vp_bmp_ids=[1],
    return_rib_history=True,
    rib_status=True,
    base_url=BASE_URL,
    api_key=API_KEY,
)
vp = vps[0]
print(vp.id, vp.ip, vp.bmp_feed_types)
print(vp.rib_history, vp.rib_status)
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

## Count Updates

```python
bucketed = count(
    vp,
    start_date="2026-06-24T18:20:00",
    end_date="2026-06-24T18:25:00",
    interval_time=60,
    base_url=BASE_URL,
    api_key=API_KEY,
)
print(bucketed[0])
```
