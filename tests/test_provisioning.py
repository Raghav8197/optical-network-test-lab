"""Automated tests for DWDM wavelength provisioning and de-provisioning (Cases 1-5, 17)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from tests.conftest import ApiClient


TEST_DATA_PATH = Path(__file__).resolve().parent / "test_data.json"
with TEST_DATA_PATH.open("r", encoding="utf-8") as _f:
    _TEST_DATA = json.load(_f)


def test_successful_wavelength_provisioning(api_client: ApiClient) -> None:
    """Test Case 1: Provision a valid supported wavelength from Node A to Node C."""
    payload = {
        "channel_id": "CH-PROV-01",
        "wavelength_nm": 1550.12,
        "source_node": "NODE-A",
        "destination_node": "NODE-C",
    }
    response = api_client.post("/channels/provision", json_body=payload)

    assert response.status_code == 201
    body = response.json()
    channel = body["channel"]
    assert channel["channel_id"] == "CH-PROV-01"
    assert channel["wavelength_nm"] == 1550.12
    assert channel["status"] == "UP"
    assert channel["route_links"] == ["LINK-A-B", "LINK-B-C"]

    avail = api_client.get(
        "/channels/availability",
        params={"wavelength_nm": 1550.12, "source_node": "NODE-A", "destination_node": "NODE-C"},
    )
    assert avail.status_code == 200
    assert avail.json()["available"] is False


def test_duplicate_wavelength_rejection(
    api_client: ApiClient, provisioned_channel: dict
) -> None:
    """Test Case 2: Reject duplicate wavelength allocation on an already occupied link."""
    duplicate_wl_payload = {
        "channel_id": "CH-DUP-WL",
        "wavelength_nm": provisioned_channel["wavelength_nm"],
        "source_node": "NODE-A",
        "destination_node": "NODE-C",
    }
    resp = api_client.post("/channels/provision", json_body=duplicate_wl_payload)
    assert resp.status_code == 409
    assert resp.json()["error_code"] == "DUPLICATE_CHANNEL"

    duplicate_id_payload = {
        "channel_id": provisioned_channel["channel_id"],
        "wavelength_nm": 1550.92,
        "source_node": "NODE-A",
        "destination_node": "NODE-C",
    }
    resp_id = api_client.post("/channels/provision", json_body=duplicate_id_payload)
    assert resp_id.status_code == 409
    assert resp_id.json()["error_code"] == "DUPLICATE_CHANNEL"


@pytest.mark.parametrize("bad_wavelength", _TEST_DATA["invalid_wavelengths"])
def test_invalid_wavelength_configuration(
    api_client: ApiClient, bad_wavelength: float
) -> None:
    """Test Case 3: Reject wavelengths outside the configured simulator DWDM grid."""
    payload = {
        "channel_id": f"CH-INVALID-{bad_wavelength}",
        "wavelength_nm": bad_wavelength,
        "source_node": "NODE-A",
        "destination_node": "NODE-C",
    }
    resp = api_client.post("/channels/provision", json_body=payload)
    assert resp.status_code == 422
    assert resp.json()["error_code"] == "INVALID_WAVELENGTH"


def test_successful_wavelength_removal(
    api_client: ApiClient, provisioned_channel: dict
) -> None:
    """Test Case 4: Remove a provisioned channel and verify wavelength is freed."""
    channel_id = provisioned_channel["channel_id"]
    wavelength = provisioned_channel["wavelength_nm"]

    del_resp = api_client.delete(f"/channels/{channel_id}")
    assert del_resp.status_code == 200
    assert del_resp.json()["released_wavelength_nm"] == wavelength

    list_resp = api_client.get("/channels")
    assert list_resp.status_code == 200
    assert list_resp.json()["count"] == 0

    avail_resp = api_client.get(
        "/channels/availability",
        params={"wavelength_nm": wavelength, "source_node": "NODE-A", "destination_node": "NODE-C"},
    )
    assert avail_resp.status_code == 200
    assert avail_resp.json()["available"] is True


def test_removal_of_non_existent_wavelength(api_client: ApiClient) -> None:
    """Test Case 5: Return 404 when attempting to delete an unknown channel."""
    resp = api_client.delete("/channels/CH-DOES-NOT-EXIST")
    assert resp.status_code == 404
    assert resp.json()["error_code"] == "RESOURCE_NOT_FOUND"


def test_multiple_channel_provisioning(
    api_client: ApiClient, test_data: dict
) -> None:
    """Test Case 17: Provision multiple distinct wavelengths concurrently across the network."""
    channels = test_data["valid_channels"]
    for item in channels:
        resp = api_client.post("/channels/provision", json_body=item)
        assert resp.status_code == 201
        assert resp.json()["channel"]["status"] == "UP"

    list_resp = api_client.get("/channels")
    assert list_resp.status_code == 200
    body = list_resp.json()
    assert body["count"] == len(channels)
    provisioned_ids = {ch["channel_id"] for ch in body["channels"]}
    assert provisioned_ids == {item["channel_id"] for item in channels}
