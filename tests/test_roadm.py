"""Automated tests for ROADM operations (add, drop, pass-through, invalid routing: Cases 6-9)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from tests.conftest import ApiClient


TEST_DATA_PATH = Path(__file__).resolve().parent / "test_data.json"
with TEST_DATA_PATH.open("r", encoding="utf-8") as _f:
    _TEST_DATA = json.load(_f)


def test_roadm_add_operation(api_client: ApiClient) -> None:
    """Test Case 6: Add a local wavelength at ROADM Node B toward Node C."""
    payload = {
        "channel_id": "CH-ADD-01",
        "wavelength_nm": 1553.33,
        "node_id": "NODE-B",
        "egress_link": "LINK-B-C",
    }
    resp = api_client.post("/roadm/add", json_body=payload)
    assert resp.status_code == 201
    channel = resp.json()["channel"]
    assert channel["roadm_action"] == "ADD"
    assert channel["source_node"] == "NODE-B"
    assert channel["destination_node"] == "NODE-C"
    assert channel["route_links"] == ["LINK-B-C"]
    assert channel["status"] == "UP"


def test_roadm_drop_operation(api_client: ApiClient) -> None:
    """Test Case 7: Drop an incoming wavelength from Node A locally at ROADM Node B."""
    provision_resp = api_client.post(
        "/channels/provision",
        json_body={
            "channel_id": "CH-DROP-01",
            "wavelength_nm": 1554.13,
            "source_node": "NODE-A",
            "destination_node": "NODE-C",
        },
    )
    assert provision_resp.status_code == 201

    drop_resp = api_client.post(
        "/roadm/drop",
        json_body={
            "channel_id": "CH-DROP-01",
            "wavelength_nm": 1554.13,
            "node_id": "NODE-B",
            "ingress_link": "LINK-A-B",
        },
    )
    assert drop_resp.status_code == 200
    channel = drop_resp.json()["channel"]
    assert channel["roadm_action"] == "DROP"
    assert channel["destination_node"] == "NODE-B"
    assert channel["route_links"] == ["LINK-A-B"]

    # Wavelength 1554.13 nm is now freed on LINK-B-C and can be added locally at Node B.
    add_reused = api_client.post(
        "/roadm/add",
        json_body={
            "channel_id": "CH-REUSE-BC",
            "wavelength_nm": 1554.13,
            "node_id": "NODE-B",
            "egress_link": "LINK-B-C",
        },
    )
    assert add_reused.status_code == 201


def test_roadm_pass_through_operation(api_client: ApiClient) -> None:
    """Test Case 8: Pass an optical wavelength transparently through ROADM Node B."""
    payload = {
        "channel_id": "CH-PASS-01",
        "wavelength_nm": 1554.94,
        "node_id": "NODE-B",
        "ingress_link": "LINK-A-B",
        "egress_link": "LINK-B-C",
    }
    resp = api_client.post("/roadm/pass-through", json_body=payload)
    assert resp.status_code == 200
    channel = resp.json()["channel"]
    assert channel["roadm_action"] == "PASS_THROUGH"
    assert channel["route_links"] == ["LINK-A-B", "LINK-B-C"]
    assert channel["status"] == "UP"


@pytest.mark.parametrize("case", _TEST_DATA["invalid_roadm_routes"])
def test_invalid_wavelength_routing(api_client: ApiClient, case: dict) -> None:
    """Test Case 9: Reject invalid ROADM nodes, loopbacks, and illegal link directions."""
    resp = api_client.post(case["endpoint"], json_body=case["payload"])
    assert resp.status_code == case["expected_status"], case["description"]
    assert resp.json()["error_code"] == "INVALID_ROUTING"
