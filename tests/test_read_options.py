from inspect import Parameter, signature
from unittest.mock import Mock

import pytest

import pybgproutesapi as api
from pybgproutesapi.endpoints import internal
from pybgproutesapi.utils.vp import VPBGP


def test_rib_keeps_legacy_transport_and_sends_structured_options_in_post(monkeypatch):
    legacy = {"bgp": {"1": {"203.0.113.0/24": ["64512", "", "", "", -1]}}}
    modern = {"bgp": {"1": {"('0:64512:7', '203.0.113.0/24', 3)": {"labels": [16000]}}}}
    get = Mock(return_value=legacy)
    post = Mock(return_value=modern)
    monkeypatch.setattr("pybgproutesapi.endpoints.rib.get", get)
    monkeypatch.setattr("pybgproutesapi.endpoints.rib.post", post)
    vp = VPBGP(1, "192.0.2.1", 64512, "default")

    assert api.rib(vp, "2026-01-01") == legacy
    assert "data_safi" not in get.call_args.args[1]

    keys = [("0:64512:7", "203.0.113.0/24", 3)]
    assert api.rib(vp, "2026-01-01", data_safi=128, nlri_exact_match=keys,
                   label_stack_filter=[[16000]]) == modern
    assert post.call_args.args[1]["nlri_exact_match"] == keys
    assert post.call_args.args[1]["label_stack_filter"] == [[16000]]
    assert post.call_args.args[1]["data_safi"] == 128


def test_bmp_updates_posts_new_filters(monkeypatch):
    post = Mock(return_value={"in": []})
    monkeypatch.setattr(internal, "post", post)
    assert api.bmp_updates_for_analysis(7, "1", "2", data_safi=70,
                                       route_type_filter=[2, 5], type_filter="A") == {"in": []}
    assert post.call_args.args[1]["route_type_filter"] == [2, 5]
    assert post.call_args.args[1]["type_filter"] == "A"


@pytest.mark.parametrize("endpoint", ["vantage_points", "routers", "updates", "rib", "topology",
                                     "count", "bmp_rib_with_status", "bmp_updates_for_analysis"])
def test_safi_is_keyword_only(endpoint):
    assert signature(getattr(api, endpoint)).parameters["data_safi"].kind == Parameter.KEYWORD_ONLY


def test_multiple_bmp_feeds_use_the_same_csv_as_the_direct_wrapper(monkeypatch):
    from pybgproutesapi.utils.vp import VPBMP

    get = Mock(return_value={})
    monkeypatch.setattr("pybgproutesapi.endpoints.rib.get", get)
    api.rib(VPBMP(1, "192.0.2.1", 64512, "default"), "2026-01-01",
            bmp_feed_type=["bmp_adj_in_pre", "bmp_adj_in_post"], data_safi=128)
    assert get.call_args.args[1]["bmp_feed_type"] == "bmp_adj_in_pre,bmp_adj_in_post"


@pytest.mark.parametrize("method, filters", [("get", {}), ("post", {"label_filter": [16000]})])
def test_updates_preserves_transport_arguments_with_safi(monkeypatch, method, filters):
    send = Mock(return_value={"data": {}})
    monkeypatch.setattr(f"pybgproutesapi.endpoints.updates.{method}", send)
    vp = VPBGP(1, "192.0.2.1", 64512)
    result = api.updates(vp, "1", "2", details=True, base_url="https://data.example.org",
                         api_key="test-key", data_safi=128, **filters)

    assert result == {"data": {}}
    path, params, details = send.call_args.args
    assert path == "/updates" and details is True
    assert params["data_safi"] == 128
    assert all(params[key] == value for key, value in filters.items())
    assert send.call_args.kwargs == {"base_url": "https://data.example.org", "api_key": "test-key"}


def test_vantage_points_combines_vrf_and_rib_status_with_family_sizes(monkeypatch):
    sizes = {"-1_1_128": 42}
    get = Mock(return_value={"bgp": [{"id": 1, "ip": "192.0.2.1", "asn": 64512, "rib_sizes": sizes}]})
    monkeypatch.setattr("pybgproutesapi.endpoints.vantage_points.get", get)

    vp, = api.vantage_points(vrf_names=["blue", "red"], return_rib_status=True, data_safi=128)
    params = get.call_args.args[1]
    assert params["vrf_names"] == "blue,red"
    assert params["return_rib_status"] is True
    assert params["data_safi"] == 128
    assert vp.rib_sizes == sizes
