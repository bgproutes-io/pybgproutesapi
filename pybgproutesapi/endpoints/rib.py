from ..utils.read_options import route_options
from typing import List, Optional, Any, Dict, Union, Tuple
from ..utils.vp import VPBGP, VPBMP
from ..utils.query import get, post, _csv

def rib(
    vps: Union[VPBGP | VPBMP, List[VPBGP | VPBMP]],
    date: str,
    bmp_feed_type: Optional[Union[List[str], str]] = None,
    data_afi: int = None,
    prefix_filter: Optional[Union[List[Tuple[str, str]], str]] = None,
    prefix_exact_match: Optional[Union[List[str], str]] = None,
    return_aspath: bool = True,
    aspath_exact_match: Optional[Union[List[str], str]] = None,
    aspath_regexp: Optional[str] = None,
    aspath_negative_regexp: bool = False,
    return_community: bool = True,
    community_regexp: Optional[str] = None,
    community_negative_regexp: bool = False,
    return_count: bool = False,
    return_rov_status: bool = False,
    get_live_rov_status: bool = False,
    return_aspa_status: bool = False,
    rov_status_filter: Optional[Union[List[str], str]] = None,
    aspa_status_filter: Optional[Union[List[str], str]] = None,
    start_index: Optional[int] = None,
    stop_index: Optional[int] = None,
    get_metadata: bool = False,
    details: bool = False,
    base_url: str = None,
    api_key: str = None,
    *,
    data_safi: Optional[int] = None,
    return_additional_info: Optional[bool] = None,
    bmp_filtered_only: Optional[bool] = None,
    use_updates: Optional[bool] = None,
    **route_filters: Any,
) -> Any:
    # Normalize prefix_filter
    if isinstance(prefix_filter, list):
        pf_str = ",".join(f"{op}:{prefix}" for op, prefix in prefix_filter)
    else:
        pf_str = prefix_filter  # already a string or None

    if not isinstance(vps, list):
        vps = [vps]

    vp_bgp_ids = []
    vp_bmp_ids = []

    for vp in vps:
        if vp.peering_protocol == 'bgp':
            vp_bgp_ids.append(vp.unique_id)
        else:
            vp_bmp_ids.append(vp.unique_id)

    params = {
        "vp_bgp_ids": _csv(vp_bgp_ids) if vp_bgp_ids else None,
        "vp_bmp_ids": _csv(vp_bmp_ids) if vp_bmp_ids else None,
        "bmp_feed_type": _csv(bmp_feed_type),
        "date": date,
        "data_afi": data_afi,
        "prefix_filter": pf_str,
        "prefix_exact_match": _csv(prefix_exact_match),
        "return_aspath": return_aspath,
        "aspath_exact_match": _csv(aspath_exact_match),
        "aspath_regexp": aspath_regexp,
        "aspath_negative_regexp": aspath_negative_regexp,
        "return_community": return_community,
        "community_regexp": community_regexp,
        "community_negative_regexp": community_negative_regexp,
        "return_count": return_count,
        "return_rov_status": return_rov_status,
        "get_live_rov_status": get_live_rov_status,
        "return_aspa_status": return_aspa_status,
        "rov_status_filter": _csv(rov_status_filter),
        "aspa_status_filter": _csv(aspa_status_filter),
        "start_index": start_index,
        "stop_index": stop_index,
        "get_metadata": get_metadata,
    }
    filters = route_options(route_filters)
    params.update(filters)
    if data_safi is not None:
        params["data_safi"] = data_safi
    if return_additional_info is not None:
        params["return_additional_info"] = return_additional_info
    if bmp_filtered_only is not None:
        params["bmp_filtered_only"] = bmp_filtered_only
    if use_updates is not None:
        params["use_updates"] = use_updates


    # Use POST if large lists are provided
    if (filters or return_additional_info is not None or bmp_filtered_only is not None or use_updates is not None or len(vp_bgp_ids) + len(vp_bmp_ids) > 100
        or (isinstance(aspath_exact_match, list) and len(aspath_exact_match) > 10)
        or (isinstance(prefix_exact_match, list) and len(prefix_exact_match) > 10)
    ):
        return post("/rib", params, details, base_url=base_url, api_key=api_key)
    else:
        return get("/rib", params, details, base_url=base_url, api_key=api_key)
