"""Fault injection and network recovery service for links and optical channels."""

from __future__ import annotations

from datetime import datetime, timezone

from app.core.exceptions import InvalidFaultOperationError
from app.core.logging_config import get_logger
from app.models.alarm import Alarm, AlarmSeverity, AlarmStatus, AlarmType
from app.models.channel import ChannelFaultType, FaultDegradationRequest, OpticalChannel
from app.models.device import LinkStatus
from app.services.network_state import OpticalNetworkState


logger = get_logger("fault_manager")


class FaultManagerService:
    """Simulates fibre cuts, signal loss, power/OSNR degradation, alarms, and recovery."""

    def __init__(self, state: OpticalNetworkState) -> None:
        self._state = state

    def disconnect_link(self, link_id: str) -> dict:
        """Simulate a fibre disconnection on a link, raise LOS alarm, and down affected channels."""
        with self._state.lock:
            link = self._state.get_link(link_id)
            link.status = LinkStatus.DOWN

            affected_channels: list[OpticalChannel] = []
            for channel in self._state.channels.values():
                if link_id in channel.route_links:
                    self._state.evaluate_channel_health(channel)
                    affected_channels.append(channel)

            alarm = self._state.raise_alarm(
                alarm_type=AlarmType.LOS,
                severity=AlarmSeverity.CRITICAL,
                source_id=link_id,
                source_type="LINK",
                description=(
                    f"Loss of Signal (LOS) detected due to simulated fibre disconnection on {link_id}."
                ),
                affected_channels=[ch.channel_id for ch in affected_channels],
            )

            self._state.refresh_device_statuses()

            logger.error(
                "Fibre disconnected | link=%s alarm=%s affected_channels=%s",
                link_id,
                alarm.alarm_id,
                [ch.channel_id for ch in affected_channels],
            )

            return {
                "message": f"Link '{link_id}' disconnected (simulated fibre cut).",
                "link_id": link_id,
                "link_status": link.status.value,
                "alarm": alarm.model_dump(mode="json"),
                "affected_channels": [ch.channel_id for ch in affected_channels],
            }

    def restore_link(self, link_id: str) -> dict:
        """Restore a disconnected fibre link, clear LOS alarm, and re-evaluate channels."""
        with self._state.lock:
            link = self._state.get_link(link_id)
            link.status = LinkStatus.UP

            cleared_alarms = self._state.clear_alarms_for_source(
                source_id=link_id, alarm_type=AlarmType.LOS
            )

            re_evaluated: list[dict] = []
            for channel in self._state.channels.values():
                if link_id in channel.route_links:
                    self._state.evaluate_channel_health(channel)
                    re_evaluated.append(
                        {
                            "channel_id": channel.channel_id,
                            "status": channel.status.value,
                            "rx_power_dbm": channel.rx_power_dbm,
                            "osnr_db": channel.osnr_db,
                        }
                    )

            self._state.refresh_device_statuses()

            logger.info(
                "Fibre restored | link=%s cleared_alarms=%s re_evaluated_channels=%s",
                link_id,
                [a.alarm_id for a in cleared_alarms],
                [c["channel_id"] for c in re_evaluated],
            )

            return {
                "message": f"Link '{link_id}' restored.",
                "link_id": link_id,
                "link_status": link.status.value,
                "cleared_alarms": [a.alarm_id for a in cleared_alarms],
                "channels": re_evaluated,
            }

    def inject_channel_fault(self, request: FaultDegradationRequest) -> dict:
        """Inject low optical power, degraded OSNR, or signal loss onto a specific channel."""
        with self._state.lock:
            channel = self._state.get_channel(request.channel_id)
            thresholds = self._state.config.thresholds
            nominal = self._state.config.nominal_telemetry

            if request.fault_type == ChannelFaultType.FIBRE_CUT:
                raise InvalidFaultOperationError(
                    "Use POST /faults/disconnect/{link_id} to simulate a fibre cut."
                )

            if request.fault_type not in channel.active_faults:
                channel.active_faults.append(request.fault_type)

            if request.fault_type == ChannelFaultType.LOW_POWER:
                injected_power = (
                    request.rx_power_dbm
                    if request.rx_power_dbm is not None
                    else thresholds.input_power_min_dbm - 6.0
                )
                channel.rx_power_dbm = round(injected_power, 2)
                alarm = self._state.raise_alarm(
                    alarm_type=AlarmType.LOW_OPTICAL_POWER,
                    severity=AlarmSeverity.MAJOR,
                    source_id=channel.channel_id,
                    source_type="CHANNEL",
                    description=(
                        f"Low optical power ({channel.rx_power_dbm} dBm) on channel {channel.channel_id}."
                    ),
                    affected_channels=[channel.channel_id],
                )
            elif request.fault_type == ChannelFaultType.DEGRADED_OSNR:
                injected_osnr = (
                    request.osnr_db
                    if request.osnr_db is not None
                    else thresholds.osnr_min_db - 5.5
                )
                channel.osnr_db = round(injected_osnr, 2)
                alarm = self._state.raise_alarm(
                    alarm_type=AlarmType.DEGRADED_OSNR,
                    severity=AlarmSeverity.MAJOR,
                    source_id=channel.channel_id,
                    source_type="CHANNEL",
                    description=(
                        f"Degraded OSNR ({channel.osnr_db} dB) on channel {channel.channel_id}."
                    ),
                    affected_channels=[channel.channel_id],
                )
            else:
                # SIGNAL_LOSS
                channel.rx_power_dbm = (
                    request.rx_power_dbm
                    if request.rx_power_dbm is not None
                    else nominal.los_floor_power_dbm
                )
                channel.osnr_db = 0.0
                alarm = self._state.raise_alarm(
                    alarm_type=AlarmType.SIGNAL_LOSS,
                    severity=AlarmSeverity.CRITICAL,
                    source_id=channel.channel_id,
                    source_type="CHANNEL",
                    description=(
                        f"Optical signal loss injected on channel {channel.channel_id}."
                    ),
                    affected_channels=[channel.channel_id],
                )

            channel.updated_at = datetime.now(timezone.utc)
            self._state.evaluate_channel_health(channel)
            self._state.refresh_device_statuses()

            logger.warning(
                "Channel fault injected | channel=%s fault=%s status=%s",
                channel.channel_id,
                request.fault_type.value,
                channel.status.value,
            )

            return {
                "message": f"Injected {request.fault_type.value} on channel '{channel.channel_id}'.",
                "channel": channel.model_dump(mode="json"),
                "alarm": alarm.model_dump(mode="json"),
            }

    def clear_channel_faults(self, channel_id: str) -> dict:
        """Clear channel-level signal faults and restore nominal telemetry if links are UP."""
        with self._state.lock:
            channel = self._state.get_channel(channel_id)
            channel.active_faults = [
                f for f in channel.active_faults if f == ChannelFaultType.FIBRE_CUT
            ]
            cleared = self._state.clear_alarms_for_source(source_id=channel_id)
            self._state.evaluate_channel_health(channel)
            self._state.refresh_device_statuses()

            logger.info(
                "Cleared channel faults | channel=%s status=%s",
                channel_id,
                channel.status.value,
            )

            return {
                "message": f"Cleared channel faults for '{channel_id}'.",
                "channel": channel.model_dump(mode="json"),
                "cleared_alarms": [a.alarm_id for a in cleared],
            }

    def list_alarms(self, active_only: bool = False) -> list[Alarm]:
        """Return all alarms, optionally filtered to ACTIVE alarms only."""
        with self._state.lock:
            alarms = list(self._state.alarms.values())
            if active_only:
                alarms = [a for a in alarms if a.status == AlarmStatus.ACTIVE]
            return alarms
