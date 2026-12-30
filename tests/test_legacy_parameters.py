from unittest.mock import patch

import pytest

import pybgproutesapi


@pytest.mark.parametrize("name", ["rib_status", "return_rib_status"])
def test_vantage_points_rib_status_aliases(name):
    with patch("pybgproutesapi.endpoints.vantage_points.get", return_value={"bgp": [], "bmp": []}) as get:
        assert pybgproutesapi.vantage_points(**{name: True}) == []
    assert get.call_args.args[1]["return_rib_status"] is True


def test_monitoring_uses_parent_filters():
    with patch("pybgproutesapi.endpoints.monitoring.get", return_value={}) as get:
        pybgproutesapi.monitoring("2026-01-01", "2026-01-02", ["192.0.2.1"], [64500, 64501], 60)
    path, params, details = get.call_args.args
    assert path == "/monitoring"
    assert params["bmp_parent_asns"] == "64500,64501"
    assert params["bmp_parent_ips"] == "192.0.2.1"
    assert params["frequency"] == 60
    assert details is False
