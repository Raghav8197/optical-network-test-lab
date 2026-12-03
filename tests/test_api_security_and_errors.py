"""Automated tests for API authentication and error handling (Cases 19, 20)."""

from __future__ import annotations

import requests

from tests.conftest import ApiClient


def test_api_authentication_validation(
    live_server_url: str, api_client: ApiClient
) -> None:
    """Test Case 19: Validate X-API-Key enforcement and public /health access."""
    # /health should be accessible without credentials.
    health_resp = requests.get(f"{live_server_url}/health", timeout=5)
    assert health_resp.status_code == 200
    assert health_resp.json()["status"] == "healthy"

    # Missing API key returns 401 Unauthorized.
    missing_key_resp = requests.get(f"{live_server_url}/devices", timeout=5)
    assert missing_key_resp.status_code == 401

    # Invalid API key returns 403 Forbidden.
    wrong_key_resp = requests.get(
        f"{live_server_url}/devices",
        headers={"X-API-Key": "invalid-secret-key"},
        timeout=5,
    )
    assert wrong_key_resp.status_code == 403

    # Valid API key succeeds.
    valid_resp = api_client.get("/devices")
    assert valid_resp.status_code == 200
    assert len(valid_resp.json()["devices"]) == 3


def test_api_error_handling(api_client: ApiClient) -> None:
    """Test Case 20: Verify structured 404, 409, and 422 JSON error responses."""
    # 404 for unknown device status and unknown monitoring target.
    dev_404 = api_client.get("/devices/NODE-UNKNOWN/status")
    assert dev_404.status_code == 404
    assert dev_404.json()["error_code"] == "RESOURCE_NOT_FOUND"

    mon_404 = api_client.get("/monitoring/NODE-UNKNOWN")
    assert mon_404.status_code == 404
    assert mon_404.json()["error_code"] == "RESOURCE_NOT_FOUND"

    # 404 for unknown link disconnection/restoration.
    link_404 = api_client.post("/faults/disconnect/LINK-UNKNOWN")
    assert link_404.status_code == 404
    assert link_404.json()["error_code"] == "RESOURCE_NOT_FOUND"

    # 422 for malformed/missing Pydantic fields.
    bad_payload = api_client.post("/channels/provision", json_body={"channel_id": ""})
    assert bad_payload.status_code == 422
    assert bad_payload.json()["error_code"] == "VALIDATION_ERROR"

    # 409 when provisioning over a disconnected link.
    api_client.post("/faults/disconnect/LINK-A-B")
    down_link_prov = api_client.post(
        "/channels/provision",
        json_body={
            "channel_id": "CH-BLOCKED",
            "wavelength_nm": 1550.12,
            "source_node": "NODE-A",
            "destination_node": "NODE-C",
        },
    )
    assert down_link_prov.status_code == 409
    assert down_link_prov.json()["error_code"] == "LINK_UNAVAILABLE"
