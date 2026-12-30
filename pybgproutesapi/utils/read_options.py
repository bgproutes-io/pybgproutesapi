"""Shared handling for additional route filters in the Python clients."""

from typing import Any


ROUTE_FILTERS = frozenset({
    "nlri_exact_match",
    "add_path_id_filter",
    "local_pref_filter",
    "med_filter",
    "origin_filter",
    "otc_filter",
    "nexthop_filter",
    "large_community_filter",
    "route_distinguisher_filter",
    "rd_type_filter",
    "route_target_filter",
    "route_origin_filter",
    "label_filter",
    "label_stack_filter",
    "label_depth_filter",
    "route_type_filter",
    "eth_tag_filter",
    "mac_filter",
    "ip_address_filter",
    "originator_ip_filter",
    "multicast_source_filter",
    "multicast_group_filter",
    "region_id_filter",
    "referenced_route_type_filter",
    "referenced_nlri_filter",
    "esi_filter",
    "evpn_gateway_ip_filter",
    "evpn_label_fields_filter",
    "evpn_flags_filter",
    "evpn_maximum_response_time_raw_filter",
    "evpn_reserved_filter",
    "flow_component_filter",
    "flow_prefix_filter",
    "flow_prefix_offset_filter",
    "flow_action_filter",
    "flow_action_hex_filter",
})


def route_options(filters: dict[str, Any]) -> dict[str, Any]:
    if unknown := filters.keys() - ROUTE_FILTERS:
        raise TypeError(f"Unknown route filters: {', '.join(sorted(unknown))}")
    return {name: value for name, value in filters.items() if value is not None}
