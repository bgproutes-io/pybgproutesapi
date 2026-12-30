from typing import List, Optional, Any, Dict, Union, Tuple
from ..utils.vp import VPBGP, VPBMP
from ..utils.query import get, post, _csv

def vantage_points(
    vp_bgp_ids: Optional[Union[List[str], str]] = None,
    vp_bmp_ids: Optional[Union[List[str], str]] = None,
    vp_ips: Optional[Union[List[str], str]] = None,
    vp_asns: Optional[Union[List[int], str]] = None,
    peering_protocol: Optional[str] = None,
    bmp_parent_ips: Optional[Union[List[str], str]] = None,
    bmp_parent_asns: Optional[Union[List[int], str]] = None,
    bmp_parent_source_ips: Optional[Union[List[str], str]] = None,
    date: Optional[str] = None,
    date_end: Optional[str] = None,
    data_afi: Optional[int] = None,
    sources: Optional[Union[List[str], str]] = None,
    countries: Optional[Union[List[str], str]] = None,
    org_countries: Optional[Union[List[str], str]] = None,
    rib_size_v4: Optional[tuple] = None,
    rib_size_v6: Optional[tuple] = None,
    ixp_ids: Optional[Union[List[str], str]] = None,
    ixp_names: Optional[Union[List[str], str]] = None,
    ixp_is_rs: Optional[bool] = None,
    bmp_parent_ixp_is_rs: Optional[bool] = None,
    status: Optional[Union[List[str], str]] = None,
    return_status_history: Optional[bool] = False,
    return_rib_history: Optional[bool] = False,
    rib_status: Optional[bool] = False,
    return_metadata: Optional[bool] = False,
    details: Optional[bool] = False,
    base_url: str = None,
    api_key: str = None,
    vrf_names: Optional[Union[List[str], str]] = None,
    *,
    return_rib_status: Optional[bool] = None,
    data_safi: Optional[int] = None,
) -> List[Union[VPBGP, VPBMP]]:
    # Normalize params to CSV where the API expects comma-separated strings
    params = {
        "vp_bgp_ids": _csv(vp_bgp_ids),
        "vp_bmp_ids": _csv(vp_bmp_ids),
        "vp_ips": _csv(vp_ips),
        "vp_asns": _csv(vp_asns),
        "vrf_names": _csv(vrf_names),
        "peering_protocol": peering_protocol,
        "bmp_parent_ips": _csv(bmp_parent_ips),
        "bmp_parent_asns": _csv(bmp_parent_asns),
        "bmp_parent_source_ips": _csv(bmp_parent_source_ips),
        "date": date,  # pass through (API may expect ISO string or day)
        "date_end": date_end,  # pass through (API may expect ISO string or day)
        "data_afi": data_afi,
        "sources": _csv(sources),
        "countries": _csv(countries),
        "org_countries": _csv(org_countries),
        "rib_size_v4": f"{rib_size_v4[0]},{rib_size_v4[1]}" if rib_size_v4 else None,
        "rib_size_v6": f"{rib_size_v6[0]},{rib_size_v6[1]}" if rib_size_v6 else None,
        "ixp_ids": _csv(ixp_ids),
        "ixp_names": _csv(ixp_names),
        "ixp_is_rs": ixp_is_rs,
        "bmp_parent_ixp_is_rs": bmp_parent_ixp_is_rs,
        "status": _csv(status),
        "return_status_history": return_status_history,
        "return_rib_history": return_rib_history,
        "return_rib_status": rib_status if return_rib_status is None else return_rib_status,
        "return_metadata": return_metadata
    }
    if data_safi is not None:
        params["data_safi"] = data_safi


    items = get("/vantage_points", params, details, base_url=base_url, api_key=api_key)

    if details:
        vp_items = items['data']
    else:
        vp_items = items

    vps = parse_vps(vp_items)

    if details:
        return {'seconds': items['seconds'], 'bytes': items['bytes'], 'data': vps}
    else:
        return vps



def parse_vps(vp_items: dict[str, list[dict[str, int | str]]]):
    vps: List[Union[VPBGP, VPBMP]] = []

    for it in vp_items.get('bgp', []):
        # Common fields with fallbacks for possible key names
        unique_id = it.get("id")
        ip = it.get("ip")
        asn = it.get("asn")
        vrf_name = it.get("vrf_name")

        if unique_id is None:
            continue

        # Optional common fields
        source = it.get("source")
        rib_size_v4 = it.get("rib_size_v4")
        rib_size_v6 = it.get("rib_size_v6")
        country = it.get("country")
        org_name = it.get("org_name")
        org_country = it.get("org_country")
        ixp_id = it.get("ixp_id")
        ixp_name = it.get("ixp_name")
        ixp_is_rs = it.get("ixp_is_rs")
        status = it.get("status")
        status_since = it.get("status_since")
        status_history = it.get("status_history")
        rib_status = it.get('rib_status')
        rib_history = it.get('rib_history')
        metadata = it.get('metadata')

        # Build objects
        vps.append(
            VPBGP(
                unique_id=int(unique_id),
                ip=str(ip),
                asn=int(asn),
                vrf_name=vrf_name,
                source=source,
                rib_size_v4=rib_size_v4,
                rib_sizes=it.get("rib_sizes"),
                rib_size_v6=rib_size_v6,
                country=country,
                org_name=org_name,
                org_country=org_country,
                ixp_id=ixp_id,
                ixp_name=ixp_name,
                ixp_is_rs=ixp_is_rs,
                status=status,
                status_since=status_since,
                status_history=status_history,
                rib_status=rib_status,
                rib_history=rib_history,
                metadata=metadata
            )
        )

    for it in vp_items.get('bmp', []):
        # Common fields with fallbacks for possible key names
        unique_id = it.get("id")
        ip = it.get("ip")
        asn = it.get("asn")
        vrf_name = it.get("vrf_name")

        # Optional common fields
        source = it.get("source")
        rib_size_v4 = it.get("rib_size_v4")
        rib_size_v6 = it.get("rib_size_v6")
        country = it.get("country")
        org_name = it.get("org_name")
        org_country = it.get("org_country")
        ixp_id = it.get("ixp_id")
        ixp_name = it.get("ixp_name")
        ixp_is_rs = it.get("ixp_is_rs")
        status = it.get("status")
        status_since = it.get("status_since")
        status_history = it.get("status_history")
        rib_status = it.get('rib_status')
        rib_history = it.get('rib_history')
        metadata = it.get('metadata')

        # BMP-specific info can be nested or flat depending on your API
        peer_id = it.get("peer_id", {})
        bmp_info = it.get("bmp_info", {})
        bmp_parent_org_name = bmp_info.get("parent_org_name")
        bmp_parent_asn = bmp_info.get("parent_asn")
        bmp_parent_asn_country = bmp_info.get("parent_asn_country")
        bmp_parent_ip = bmp_info.get("parent_ip")
        bmp_parent_ip_country = bmp_info.get("parent_ip_country")
        bmp_parent_source_ip = bmp_info.get("parent_source_ip")
        bmp_parent_router_name = bmp_info.get("bmp_parent_router_name")
        bmp_feed_types = bmp_info.get("feed_types")
        bmp_parent_ixp_is_rs = bmp_info.get("parent_ixp_is_rs")
        rib_size_v4_per_feed = bmp_info.get("rib_size_v4_per_feed")
        rib_size_v6_per_feed = bmp_info.get("rib_size_v6_per_feed")

        vps.append(
            VPBMP(
                unique_id=int(unique_id),
                ip=str(ip),
                asn=int(asn),
                vrf_name=vrf_name,
                source=source,
                rib_size_v4=rib_size_v4,
                rib_sizes=it.get("rib_sizes"),
                rib_size_v6=rib_size_v6,
                country=country,
                org_name=org_name,
                org_country=org_country,
                ixp_id=ixp_id,
                ixp_name=ixp_name,
                ixp_is_rs=ixp_is_rs,
                status=status,
                status_since=status_since,
                status_history=status_history,
                rib_status=rib_status,
                rib_history=rib_history,
                metadata=metadata,
                peer_id=peer_id,
                bmp_parent_org_name=bmp_parent_org_name,
                bmp_parent_asn=bmp_parent_asn,
                bmp_parent_asn_country=bmp_parent_asn_country,
                bmp_parent_ip=bmp_parent_ip,
                bmp_parent_ip_country=bmp_parent_ip_country,
                bmp_parent_source_ip=bmp_parent_source_ip,
                bmp_parent_router_name=bmp_parent_router_name,
                bmp_feed_types=[int(x) for x in bmp_feed_types] if bmp_feed_types else [],
                bmp_parent_ixp_is_rs=bmp_parent_ixp_is_rs,
                rib_size_v4_per_feed=rib_size_v4_per_feed,
                rib_size_v6_per_feed=rib_size_v6_per_feed
            )
        )

    return vps
