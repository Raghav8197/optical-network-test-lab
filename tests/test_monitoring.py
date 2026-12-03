"""Automated tests for optical power monitoring and OSNR validation (Cases 10-12)."""

from __future__ import annotations

from tests.conftest import ApiClient


def test_optical_power_within_configured_limits(
    api_client: ApiClient, provisioned_channel: dict, network_config: dict
) -> None:
    """Test Case 10: Verify healthy channel power telemetry lies within configured limits."""
    thresholds = network_config["thresholds"]

    for device_id in ("NODE-A", "NODE-B", "NODE-C"):
        resp = api_client.get(f"/monitoring/{device_id}")
        assert resp.status_code == 200
        mon = resp.json()

        assert mon["power_within_limits"] is True
        assert mon["input_power_within_limits"] is True
        assert mon["output_power_within_limits"] is True
        assert (
            thresholds["input_power_min_dbm"]
            <= mon["input_power_dbm"]
            <= thresholds["input_power_max_dbm"]
        )
        assert (
            thresholds["output_power_min_dbm"]
            <= mon["output_power_dbm"]
            <= thresholds["output_power_max_dbm"]
        )


def test_optical_power_boundary_and_outside_limits(
    api_client: ApiClient, provisioned_channel: dict, network_config: dict
) -> None:
    """Test Case 11: Detect optical power outside configured limits and verify boundary behavior."""
    channel_id = provisioned_channel["channel_id"]
    min_in = network_config["thresholds"]["input_power_min_dbm"]

    # Boundary check: exactly at input_power_min_dbm (-18.0 dBm) should be within limits.
    boundary_ok = api_client.post(
        "/faults/degrade",
        json_body={
            "channel_id": channel_id,
            "fault_type": "LOW_POWER",
            "rx_power_dbm": min_in,
        },
    )
    assert boundary_ok.status_code == 200
    mon_boundary = api_client.get("/monitoring/NODE-C").json()
    assert mon_boundary["channels"][0]["input_power_within_limits"] is True

    # Outside limits: below input_power_min_dbm (-24.5 dBm).
    api_client.post("/faults/clear/" + channel_id)
    out_of_limits = api_client.post(
        "/faults/degrade",
        json_body={
            "channel_id": channel_id,
            "fault_type": "LOW_POWER",
            "rx_power_dbm": min_in - 6.5,
        },
    )
    assert out_of_limits.status_code == 200
    assert out_of_limits.json()["channel"]["status"] == "DEGRADED"

    mon_rx = api_client.get("/monitoring/NODE-C").json()
    assert mon_rx["input_power_within_limits"] is False
    assert mon_rx["power_within_limits"] is False

    alarms = api_client.get("/alarms", params={"active_only": True}).json()["alarms"]
    assert any(a["alarm_type"] == "LOW_OPTICAL_POWER" for a in alarms)


def test_osnr_validation(
    api_client: ApiClient, provisioned_channel: dict, network_config: dict
) -> None:
    """Test Case 12: Validate OSNR passes above threshold and fails when degraded."""
    min_osnr = network_config["thresholds"]["osnr_min_db"]
    channel_id = provisioned_channel["channel_id"]

    healthy_mon = api_client.get("/monitoring/NODE-C").json()
    assert healthy_mon["osnr_db"] >= min_osnr
    assert healthy_mon["osnr_within_limits"] is True

    degrade_resp = api_client.post(
        "/faults/degrade",
        json_body={
            "channel_id": channel_id,
            "fault_type": "DEGRADED_OSNR",
            "osnr_db": min_osnr - 5.0,
        },
    )
    assert degrade_resp.status_code == 200
    assert degrade_resp.json()["channel"]["status"] == "DEGRADED"

    degraded_mon = api_client.get("/monitoring/NODE-C").json()
    assert degraded_mon["osnr_db"] < min_osnr
    assert degraded_mon["osnr_within_limits"] is False

    alarms = api_client.get("/alarms", params={"active_only": True}).json()["alarms"]
    assert any(a["alarm_type"] == "DEGRADED_OSNR" for a in alarms)
