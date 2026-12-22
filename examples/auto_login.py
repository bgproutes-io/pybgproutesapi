from bgproutes_auth import auto_login
from pybgproutesapi import vantage_points

with auto_login():
    points = vantage_points(vp_asns=[16276])

print(f"Vantage points for AS16276: {len(points)}")
for vp in points:
    print(vp.peering_protocol, vp.unique_id, vp.ip, vp.asn)
