"""Central state manager for the simulated three-node optical transport network."""

from __future__ import annotations

from datetime import datetime, timezone
import threading
import uuid

from app.core.config import NetworkConfig, load_network_config
from app.core.exceptions import (
    InvalidRoutingError,
    InvalidWavelengthError,
    ResourceNotFoundError,
)
from app.core.logging_config import get_logger
from app.models.alarm import Alarm, AlarmSeverity, AlarmStatus, AlarmType
from app.models.channel import ChannelFaultType, ChannelStatus, OpticalChannel
from app.models.device import DeviceStatus, LinkStatus, OpticalDevice, OpticalLink


logger = get_logger("network_state")


class OpticalNetworkState:
    """Thread-safe in-memory state store for devices, links, channels, and alarms."""

    ROUTE_MAP: dict[tuple[str, str], list[str]] = {
        ("NODE-A", "NODE-B"): ["LINK-A-B"],
        ("NODE-B", "NODE-C"): ["LINK-B-C"],
        ("NODE-A", "NODE-C"): ["LINK-A-B", "LINK-B-C"],
    }

    def __init__(self, config: NetworkConfig | None = None) -> None:
        self._lock = threading.RLock()
        self.config: NetworkConfig = config or load_network_config()
        self.devices: dict[str, OpticalDevice] = {}
        self.links: dict[str, OpticalLink] = {}
        self.channels: dict[str, OpticalChannel] = {}
        self.alarms: dict[str, Alarm] = {}
        self.reset()

    @property
    def lock(self) -> threading.RLock:
        """Expose re-entrant lock for atomic multi-step service operations."""
        return self._lock

    def reset(self) -> None:
        """Reset devices, links, channels, and alarms to the initial clean state."""
        with self._lock:
            self.devices = {
                item["device_id"]: OpticalDevice(**item)
                for item in self.config.devices
            }
            self.links = {
                item["link_id"]: OpticalLink(**item)
                for item in self.config.links
            }
            self.channels = {}
            self.alarms = {}
            logger.info("Simulator state initialized/reset to clean baseline.")

    def validate_wavelength(self, wavelength_nm: float) -> float:
        """Ensure the requested wavelength is in the configured supported grid."""
        rounded = round(float(wavelength_nm), 2)
        if rounded not in self.config.supported_wavelengths_nm:
            raise InvalidWavelengthError(
                f"Unsupported wavelength {wavelength_nm} nm. "
                f"Supported simulator wavelengths: {self.config.supported_wavelengths_nm}"
            )
        return rounded

    def get_device(self, device_id: str) -> OpticalDevice:
        """Retrieve a device by ID or raise ResourceNotFoundError."""
        device = self.devices.get(device_id)
        if not device:
            raise ResourceNotFoundError(f"Device '{device_id}' not found.")
        return device

    def get_link(self, link_id: str) -> OpticalLink:
        """Retrieve a link by ID or raise ResourceNotFoundError."""
        link = self.links.get(link_id)
        if not link:
            raise ResourceNotFoundError(f"Link '{link_id}' not found.")
        return link

    def get_channel(self, channel_id: str) -> OpticalChannel:
        """Retrieve a channel by ID or raise ResourceNotFoundError."""
        channel = self.channels.get(channel_id)
        if not channel:
            raise ResourceNotFoundError(f"Channel '{channel_id}' not found.")
        return channel

    def resolve_route(self, source_node: str, destination_node: str) -> list[str]:
        """Resolve a valid transport link sequence between two simulated nodes."""
        if source_node not in self.devices:
            raise InvalidRoutingError(f"Unknown source node '{source_node}'.")
        if destination_node not in self.devices:
            raise InvalidRoutingError(f"Unknown destination node '{destination_node}'.")
        route = self.ROUTE_MAP.get((source_node, destination_node))
        if not route:
            raise InvalidRoutingError(
                f"Invalid transport route from '{source_node}' to '{destination_node}'. "
                "Supported unidirectional paths: NODE-A->NODE-B, NODE-B->NODE-C, NODE-A->NODE-C."
            )
        return list(route)

    def is_wavelength_free_on_link(
        self, link_id: str, wavelength_nm: float, exclude_channel_id: str | None = None
    ) -> bool:
        """Check whether a wavelength is unallocated on a specific link."""
        self.get_link(link_id)
        for ch in self.channels.values():
            if exclude_channel_id and ch.channel_id == exclude_channel_id:
                continue
            if link_id in ch.route_links and ch.wavelength_nm == wavelength_nm:
                return False
        return True

    def sync_topology_allocations(self) -> None:
        """Recompute link wavelength allocations, device channel bindings, and node statuses."""
        with self._lock:
            for link in self.links.values():
                link.allocated_wavelengths_nm = sorted(
                    {
                        ch.wavelength_nm
                        for ch in self.channels.values()
                        if link.link_id in ch.route_links
                    }
                )

            for device in self.devices.values():
                device.active_channel_ids = []

            for ch in self.channels.values():
                nodes_touched = {ch.source_node, ch.destination_node}
                if "LINK-A-B" in ch.route_links and "LINK-B-C" in ch.route_links:
                    nodes_touched.add("NODE-B")
                for node_id in nodes_touched:
                    if node_id in self.devices:
                        self.devices[node_id].active_channel_ids.append(ch.channel_id)

            self.refresh_device_statuses()

    def refresh_device_statuses(self) -> None:
        """Update device operational status based on adjacent links and channel states."""
        with self._lock:
            for device in self.devices.values():
                connected_links = [
                    link
                    for link in self.links.values()
                    if link.source_device == device.device_id
                    or link.target_device == device.device_id
                ]
                down_links = [lk for lk in connected_links if lk.status == LinkStatus.DOWN]
                device_channels = [
                    self.channels[cid]
                    for cid in device.active_channel_ids
                    if cid in self.channels
                ]
                has_degraded_or_down_ch = any(
                    ch.status in (ChannelStatus.DOWN, ChannelStatus.DEGRADED)
                    for ch in device_channels
                )

                if down_links and len(down_links) == len(connected_links):
                    device.status = DeviceStatus.DOWN
                elif down_links or has_degraded_or_down_ch:
                    device.status = DeviceStatus.DEGRADED
                else:
                    device.status = DeviceStatus.UP

    def raise_alarm(
        self,
        alarm_type: AlarmType,
        severity: AlarmSeverity,
        source_id: str,
        source_type: str,
        description: str,
        affected_channels: list[str] | None = None,
    ) -> Alarm:
        """Create an active alarm unless an identical active alarm already exists."""
        with self._lock:
            for existing in self.alarms.values():
                if (
                    existing.status == AlarmStatus.ACTIVE
                    and existing.alarm_type == alarm_type
                    and existing.source_id == source_id
                    and existing.source_type == source_type
                ):
                    if affected_channels:
                        existing.affected_channels = sorted(
                            set(existing.affected_channels) | set(affected_channels)
                        )
                    return existing

            alarm_id = f"ALM-{uuid.uuid4().hex[:8].upper()}"
            alarm = Alarm(
                alarm_id=alarm_id,
                alarm_type=alarm_type,
                severity=severity,
                source_id=source_id,
                source_type=source_type,
                description=description,
                affected_channels=affected_channels or [],
                status=AlarmStatus.ACTIVE,
            )
            self.alarms[alarm_id] = alarm
            logger.warning(
                "Alarm raised | id=%s type=%s severity=%s source=%s:%s desc=%s",
                alarm.alarm_id,
                alarm.alarm_type.value,
                alarm.severity.value,
                alarm.source_type,
                alarm.source_id,
                alarm.description,
            )
            return alarm

    def clear_alarms_for_source(
        self, source_id: str, alarm_type: AlarmType | None = None
    ) -> list[Alarm]:
        """Clear all active alarms matching a source (and optional alarm type)."""
        with self._lock:
            cleared: list[Alarm] = []
            now = datetime.now(timezone.utc)
            for alarm in self.alarms.values():
                if alarm.status != AlarmStatus.ACTIVE:
                    continue
                if alarm.source_id != source_id:
                    continue
                if alarm_type is not None and alarm.alarm_type != alarm_type:
                    continue
                alarm.status = AlarmStatus.CLEARED
                alarm.cleared_at = now
                cleared.append(alarm)
                logger.info(
                    "Alarm cleared | id=%s type=%s source=%s:%s",
                    alarm.alarm_id,
                    alarm.alarm_type.value,
                    alarm.source_type,
                    alarm.source_id,
                )
            return cleared

    def compute_nominal_rx_power(self, route_links: list[str], tx_power_dbm: float) -> float:
        """Compute illustrative received optical power along the route."""
        total_attenuation = sum(self.links[lid].attenuation_db for lid in route_links)
        if len(route_links) > 1:
            # Simulated ROADM EDFA post-amplification compensates intermediate span loss.
            return round(tx_power_dbm - self.links[route_links[-1]].attenuation_db, 2)
        return round(tx_power_dbm - total_attenuation, 2)

    def compute_nominal_osnr(self, route_links: list[str]) -> float:
        """Compute illustrative OSNR in dB based on hop count."""
        if len(route_links) > 1:
            return self.config.nominal_telemetry.rx_osnr_db
        return self.config.nominal_telemetry.roadm_osnr_db

    def evaluate_channel_health(self, channel: OpticalChannel) -> None:
        """Re-evaluate channel status from route link health and active faults."""
        now = datetime.now(timezone.utc)
        any_link_down = any(
            self.links[lid].status == LinkStatus.DOWN for lid in channel.route_links
        )

        if any_link_down:
            if ChannelFaultType.FIBRE_CUT not in channel.active_faults:
                channel.active_faults.append(ChannelFaultType.FIBRE_CUT)
            channel.status = ChannelStatus.DOWN
            channel.rx_power_dbm = self.config.nominal_telemetry.los_floor_power_dbm
            channel.osnr_db = 0.0
            channel.updated_at = now
            return

        # Remove FIBRE_CUT fault if all route links are now UP.
        if ChannelFaultType.FIBRE_CUT in channel.active_faults:
            channel.active_faults = [
                f for f in channel.active_faults if f != ChannelFaultType.FIBRE_CUT
            ]

        if ChannelFaultType.SIGNAL_LOSS in channel.active_faults:
            channel.status = ChannelStatus.DOWN
            channel.updated_at = now
            return

        if (
            ChannelFaultType.LOW_POWER in channel.active_faults
            or ChannelFaultType.DEGRADED_OSNR in channel.active_faults
        ):
            channel.status = ChannelStatus.DEGRADED
            channel.updated_at = now
            return

        # Healthy recovery to nominal values if no faults remain.
        channel.rx_power_dbm = self.compute_nominal_rx_power(
            channel.route_links, channel.tx_power_dbm
        )
        channel.osnr_db = self.compute_nominal_osnr(channel.route_links)
        channel.status = ChannelStatus.UP
        channel.updated_at = now
