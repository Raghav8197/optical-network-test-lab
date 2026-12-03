"""Automated tests for fibre restoration and channel recovery (Cases 15, 16)."""

from __future__ import annotations

from tests.conftest import ApiClient


def test_fibre_restoration_and_channel_recovery(
    api_client: ApiClient, provisioned_channel: dict
) -> None:
    """Test Cases 15 & 16: Restoring a disconnected fibre clears LOS and restores channels."""
    channel_id = provisioned_channel["channel_id"]

    disc = api_client.post("/faults/disconnect/LINK-A-B")
    assert disc.status_code == 200
    assert disc.json()["link_status"] == "DOWN"

    restore = api_client.post("/faults/restore/LINK-A-B")
    assert restore.status_code == 200
    body = restore.json()

    assert body["link_status"] == "UP"
    assert len(body["cleared_alarms"]) == 1
    assert body["channels"][0]["channel_id"] == channel_id
    assert body["channels"][0]["status"] == "UP"

    active_alarms = api_client.get("/alarms", params={"active_only": True}).json()
    assert active_alarms["count"] == 0

    all_alarms = api_client.get("/alarms", params={"active_only": False}).json()
    assert all_alarms["alarms"][0]["status"] == "CLEARED"

    mon_rx = api_client.get("/monitoring/NODE-C").json()
    assert mon_rx["los_detected"] is False
    assert mon_rx["power_within_limits"] is True
    assert mon_rx["osnr_within_limits"] is True


def test_partial_restoration_keeps_multihop_channel_down_until_all_links_up(
    api_client: ApiClient, provisioned_channel: dict
) -> None:
    """Verify multi-hop channel remains DOWN if only one of two cut links is restored."""
    channel_id = provisioned_channel["channel_id"]

    api_client.post("/faults/disconnect/LINK-A-B")
    api_client.post("/faults/disconnect/LINK-B-C")

    # Restore first span only: channel must stay DOWN because LINK-B-C is still DOWN.
    restore_ab = api_client.post("/faults/restore/LINK-A-B")
    assert restore_ab.status_code == 200
    assert restore_ab.json()["channels"][0]["status"] == "DOWN"

    # Restore second span: channel now recovers to UP.
    restore_bc = api_client.post("/faults/restore/LINK-B-C")
    assert restore_bc.status_code == 200
    assert restore_bc.json()["channels"][0]["channel_id"] == channel_id
    assert restore_bc.json()["channels"][0]["status"] == "UP"
