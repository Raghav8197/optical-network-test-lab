"""Automated tests for fibre cuts, LOS alarms, and independent channel failures (Cases 13, 14, 18)."""

from __future__ import annotations

from tests.conftest import ApiClient


def test_fibre_disconnection_and_los_alarm_generation(
    api_client: ApiClient, provisioned_channel: dict
) -> None:
    """Test Cases 13 & 14: Disconnecting a link marks link DOWN, generates LOS alarm, and downs affected channels."""
    resp = api_client.post("/faults/disconnect/LINK-A-B")
    assert resp.status_code == 200
    body = resp.json()

    assert body["link_status"] == "DOWN"
    assert body["alarm"]["alarm_type"] == "LOS"
    assert body["alarm"]["severity"] == "CRITICAL"
    assert body["alarm"]["status"] == "ACTIVE"
    assert provisioned_channel["channel_id"] in body["affected_channels"]

    channels_resp = api_client.get("/channels").json()
    assert channels_resp["channels"][0]["status"] == "DOWN"

    mon_rx = api_client.get("/monitoring/NODE-C").json()
    assert mon_rx["los_detected"] is True
    assert mon_rx["links"]["LINK-B-C"] == "UP"

    alarms_resp = api_client.get("/alarms", params={"active_only": True}).json()
    assert alarms_resp["count"] == 1
    assert alarms_resp["alarms"][0]["alarm_type"] == "LOS"
    assert alarms_resp["alarms"][0]["source_id"] == "LINK-A-B"


def test_independent_channel_failure_by_link_and_signal(api_client: ApiClient) -> None:
    """Test Case 18: Fault on one span or channel must not affect independent channels."""
    ch_ab = api_client.post(
        "/channels/provision",
        json_body={
            "channel_id": "CH-AB-ONLY",
            "wavelength_nm": 1550.12,
            "source_node": "NODE-A",
            "destination_node": "NODE-B",
        },
    )
    assert ch_ab.status_code == 201

    ch_bc = api_client.post(
        "/channels/provision",
        json_body={
            "channel_id": "CH-BC-ONLY",
            "wavelength_nm": 1550.92,
            "source_node": "NODE-B",
            "destination_node": "NODE-C",
        },
    )
    assert ch_bc.status_code == 201

    # Disconnect only LINK-A-B: CH-AB-ONLY goes DOWN while CH-BC-ONLY remains UP.
    disc = api_client.post("/faults/disconnect/LINK-A-B")
    assert disc.status_code == 200

    channels = {ch["channel_id"]: ch for ch in api_client.get("/channels").json()["channels"]}
    assert channels["CH-AB-ONLY"]["status"] == "DOWN"
    assert channels["CH-BC-ONLY"]["status"] == "UP"

    # Also test per-channel SIGNAL_LOSS isolation on the same link.
    api_client.post("/faults/restore/LINK-A-B")
    api_client.post(
        "/channels/provision",
        json_body={
            "channel_id": "CH-BC-SECOND",
            "wavelength_nm": 1551.72,
            "source_node": "NODE-B",
            "destination_node": "NODE-C",
        },
    )
    sig_loss = api_client.post(
        "/faults/degrade",
        json_body={"channel_id": "CH-BC-SECOND", "fault_type": "SIGNAL_LOSS"},
    )
    assert sig_loss.status_code == 200

    channels_after = {ch["channel_id"]: ch for ch in api_client.get("/channels").json()["channels"]}
    assert channels_after["CH-BC-SECOND"]["status"] == "DOWN"
    assert channels_after["CH-BC-ONLY"]["status"] == "UP"
