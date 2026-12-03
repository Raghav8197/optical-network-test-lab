"""Optical signal monitoring service for power (dBm), OSNR (dB), and thresholds."""

from __future__ import annotations

from app.core.logging_config import get_logger
from app.models.channel import ChannelStatus, OpticalChannel
from app.models.device import DeviceType, LinkStatus
from app.services.network_state import OpticalNetworkState


logger = get_logger("monitoring")


class MonitoringService:
    """Computes simulated optical signal telemetry and validates configurable thresholds."""

    def __init__(self, state: OpticalNetworkState) -> None:
        self._state = state

    def evaluate_power_limits(
        self, input_power_dbm: float, output_power_dbm: float
    ) -> dict[str, bool]:
        """Validate input and output optical power against configured thresholds."""
        thresholds = self._state.config.thresholds
        input_ok = (
            thresholds.input_power_min_dbm
            <= input_power_dbm
            <= thresholds.input_power_max_dbm
        )
        output_ok = (
            thresholds.output_power_min_dbm
            <= output_power_dbm
            <= thresholds.output_power_max_dbm
        )
        return {
            "input_power_within_limits": input_ok,
            "output_power_within_limits": output_ok,
            "power_within_limits": input_ok and output_ok,
        }

    def evaluate_osnr_limit(self, osnr_db: float) -> bool:
        """Validate OSNR against the minimum configured OSNR threshold."""
        return osnr_db >= self._state.config.thresholds.osnr_min_db

    def _channel_telemetry_for_device(
        self, device_id: str, channel: OpticalChannel
    ) -> dict:
        """Derive per-channel input power, output power, and OSNR at a given node."""
        nominal = self._state.config.nominal_telemetry
        device = self._state.get_device(device_id)

        if channel.status == ChannelStatus.DOWN:
            in_power = nominal.los_floor_power_dbm
            out_power = nominal.los_floor_power_dbm
            osnr = 0.0
        elif device.device_type == DeviceType.DWDM_TX:
            in_power = nominal.tx_input_power_dbm
            out_power = channel.tx_power_dbm
            osnr = nominal.tx_osnr_db
        elif device.device_type == DeviceType.ROADM:
            in_power = (
                channel.rx_power_dbm
                if channel.destination_node == "NODE-B" or channel.active_faults
                else nominal.roadm_input_power_dbm
            )
            out_power = (
                nominal.roadm_output_power_dbm
                if "LINK-B-C" in channel.route_links
                else nominal.rx_output_power_dbm
            )
            osnr = min(channel.osnr_db, nominal.roadm_osnr_db) if channel.active_faults else nominal.roadm_osnr_db
        else:
            # DWDM_RX (NODE-C)
            in_power = channel.rx_power_dbm
            out_power = (
                nominal.rx_output_power_dbm
                if not channel.active_faults
                else round(channel.rx_power_dbm + 8.0, 2)
            )
            osnr = channel.osnr_db

        power_check = self.evaluate_power_limits(in_power, out_power)
        osnr_ok = self.evaluate_osnr_limit(osnr)

        return {
            "channel_id": channel.channel_id,
            "wavelength_nm": channel.wavelength_nm,
            "channel_status": channel.status.value,
            "input_power_dbm": round(in_power, 2),
            "output_power_dbm": round(out_power, 2),
            "osnr_db": round(osnr, 2),
            "osnr_within_limits": osnr_ok,
            **power_check,
            "active_faults": [f.value for f in channel.active_faults],
        }

    def get_device_monitoring(self, device_id: str) -> dict:
        """Return aggregated and per-channel optical monitoring telemetry for a device."""
        with self._state.lock:
            device = self._state.get_device(device_id)
            nominal = self._state.config.nominal_telemetry
            thresholds = self._state.config.thresholds

            connected_links = [
                link
                for link in self._state.links.values()
                if link.source_device == device_id or link.target_device == device_id
            ]
            link_statuses = {link.link_id: link.status.value for link in connected_links}

            channel_metrics = [
                self._channel_telemetry_for_device(device_id, self._state.channels[cid])
                for cid in device.active_channel_ids
                if cid in self._state.channels
            ]

            if channel_metrics:
                avg_in = round(
                    sum(c["input_power_dbm"] for c in channel_metrics) / len(channel_metrics),
                    2,
                )
                avg_out = round(
                    sum(c["output_power_dbm"] for c in channel_metrics) / len(channel_metrics),
                    2,
                )
                min_osnr = round(min(c["osnr_db"] for c in channel_metrics), 2)
            else:
                all_links_down = all(lk.status == LinkStatus.DOWN for lk in connected_links)
                if all_links_down:
                    avg_in = nominal.los_floor_power_dbm
                    avg_out = nominal.los_floor_power_dbm
                    min_osnr = 0.0
                elif device.device_type == DeviceType.DWDM_TX:
                    avg_in = nominal.tx_input_power_dbm
                    avg_out = nominal.tx_output_power_dbm
                    min_osnr = nominal.tx_osnr_db
                elif device.device_type == DeviceType.ROADM:
                    avg_in = nominal.roadm_input_power_dbm
                    avg_out = nominal.roadm_output_power_dbm
                    min_osnr = nominal.roadm_osnr_db
                else:
                    avg_in = nominal.rx_input_power_dbm
                    avg_out = nominal.rx_output_power_dbm
                    min_osnr = nominal.rx_osnr_db

            power_eval = self.evaluate_power_limits(avg_in, avg_out)
            osnr_ok = self.evaluate_osnr_limit(min_osnr)

            logger.info(
                "Monitoring snapshot | device=%s status=%s in=%.2fdBm out=%.2fdBm osnr=%.2fdB",
                device_id,
                device.status.value,
                avg_in,
                avg_out,
                min_osnr,
            )

            return {
                "device_id": device.device_id,
                "device_name": device.name,
                "device_type": device.device_type.value,
                "device_status": device.status.value,
                "input_power_dbm": avg_in,
                "output_power_dbm": avg_out,
                "osnr_db": min_osnr,
                "los_detected": avg_in <= thresholds.los_power_threshold_dbm,
                "osnr_within_limits": osnr_ok,
                **power_eval,
                "thresholds": thresholds.model_dump(),
                "links": link_statuses,
                "channels": channel_metrics,
            }
