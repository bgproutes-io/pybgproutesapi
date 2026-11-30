import json


def _format_json(value) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True)


def _unwrap_response(response):
    """Return API data and optional envelope lines."""
    if not isinstance(response, dict) or "data" not in response:
        return response, []

    lines = []
    if "seconds" in response:
        lines.append(f"Server execution time: {response['seconds']} seconds")
    if "bytes" in response:
        lines.append(f"Data size: {response['bytes']} bytes")
    if "info" in response:
        lines.append(f"Info: {_format_json(response['info'])}")
    return response["data"], lines


def format_updates_response(response, as_json: bool = False) -> str:
    """
    Format updates response.
    If as_json=True → pretty JSON string.
    If as_json=False → human-readable text.
    """
    if as_json:
        return json.dumps(response, indent=2, ensure_ascii=False)

    response, lines = _unwrap_response(response)
    for proto, vps in response.items():
        if proto == "metadata":
            lines.append(f"Metadata: {_format_json(vps)}")
            continue
        for vp_id, updates_list in vps.items():
            lines.append(f"Protocol: {proto} | Vantage Point: {vp_id}")
            if isinstance(updates_list, list):
                for upd in updates_list:
                    lines.append(f"  Update: {upd}")
            elif isinstance(updates_list, dict) and {"A", "W"}.issubset(updates_list):
                lines.append(f"  Update count: A: {updates_list['A']} W: {updates_list['W']}")
            else:
                lines.append(f"  Updates: {_format_json(updates_list)}")
    return "\n".join(lines)


def format_rib_response(response, as_json: bool = False) -> str:
    """
    Format RIB response.
    If as_json=True → pretty JSON string.
    If as_json=False → human-readable text.
    """
    if as_json:
        return json.dumps(response, indent=2, ensure_ascii=False)

    response, lines = _unwrap_response(response)
    for proto, vps in response.items():
        if proto == "metadata":
            lines.append(f"Metadata: {_format_json(vps)}")
            continue
        for vp_id, entries in vps.items():
            lines.append(f"Protocol: {proto} | Vantage Point: {vp_id}")
            if isinstance(entries, int):
                lines.append(f"  RIB entry count: {entries}")
                continue
            if not isinstance(entries, dict):
                lines.append(f"  RIB data: {_format_json(entries)}")
                continue
            for prefix, values in entries.items():
                if isinstance(values, list) and len(values) == 5:
                    aspath, community, aspa_status, rov_status, bmp_feed_id = values
                    lines.append(f"  Prefix: {prefix}")
                    lines.append(f"    AS Path: {aspath}")
                    lines.append(f"    Communities: {community}")
                    lines.append(f"    ROV status: {rov_status}")
                    lines.append(f"    ASPA status: {aspa_status}")
                else:  # Fallback if structure changes
                    lines.append(f"  Prefix: {prefix} → {values}")
    return "\n".join(lines)
