"""ROADM (Reconfigurable Optical Add-Drop Multiplexer) routing service for Node B."""

from __future__ import annotations

from datetime import datetime, timezone

from app.core.exceptions import (
    DuplicateChannelError,
    InvalidRoutingError,
    LinkUnavailableError,
)
from app.core.logging_config import get_logger
from app.models.channel import (
    OpticalChannel,
    RoadmActionType,
    RoadmOperationRequest,
)
from app.models.device import DeviceType, LinkStatus
from app.services.network_state import OpticalNetworkState


logger = get_logger("roadm")


class RoadmService:
    """Executes ROADM add, drop, and pass-through operations with routing validation."""

    def __init__(self, state: OpticalNetworkState) -> None:
        self._state = state

    def _validate_roadm_node(self, node_id: str) -> None:
        """Ensure the target node exists and is a ROADM."""
        if node_id not in self._state.devices:
            raise InvalidRoutingError(f"Unknown ROADM node '{node_id}'.")
        device = self._state.devices[node_id]
        if device.device_type != DeviceType.ROADM:
            raise InvalidRoutingError(
                f"Device '{node_id}' is of type '{device.device_type.value}', not a ROADM."
            )

    def _ensure_link_ready(
        self, link_id: str, wavelength_nm: float, exclude_channel_id: str | None = None
    ) -> None:
        """Verify link exists, is UP, and does not already carry the wavelength."""
        if link_id not in self._state.links:
            raise InvalidRoutingError(f"Unknown optical link '{link_id}'.")
        link = self._state.links[link_id]
        if link.status == LinkStatus.DOWN:
            raise LinkUnavailableError(
                f"Cannot execute ROADM operation: link '{link_id}' is DOWN."
            )
        if not self._state.is_wavelength_free_on_link(
            link_id, wavelength_nm, exclude_channel_id=exclude_channel_id
        ):
            raise DuplicateChannelError(
                f"Wavelength {wavelength_nm} nm is already occupied on link '{link_id}'."
            )

    def add_wavelength(self, request: RoadmOperationRequest) -> OpticalChannel:
        """Add a local wavelength at ROADM Node B onto egress link LINK-B-C."""
        with self._state.lock:
            self._validate_roadm_node(request.node_id)
            wavelength_nm = self._state.validate_wavelength(request.wavelength_nm)
            egress_link = request.egress_link or "LINK-B-C"

            if egress_link != "LINK-B-C":
                raise InvalidRoutingError(
                    f"Invalid egress link '{egress_link}' for ROADM add at '{request.node_id}'. "
                    "ROADM add must output onto 'LINK-B-C'."
                )
            if request.channel_id in self._state.channels:
                raise DuplicateChannelError(
                    f"Channel '{request.channel_id}' already exists."
                )

            self._ensure_link_ready(egress_link, wavelength_nm)

            tx_power = self._state.config.nominal_telemetry.roadm_output_power_dbm
            rx_power = self._state.compute_nominal_rx_power([egress_link], tx_power)
            osnr_db = self._state.compute_nominal_osnr([egress_link])

            channel = OpticalChannel(
                channel_id=request.channel_id,
                wavelength_nm=wavelength_nm,
                source_node=request.node_id,
                destination_node="NODE-C",
                route_links=[egress_link],
                roadm_action=RoadmActionType.ADD,
                tx_power_dbm=tx_power,
                rx_power_dbm=rx_power,
                osnr_db=osnr_db,
            )
            self._state.channels[channel.channel_id] = channel
            self._state.sync_topology_allocations()
            logger.info(
                "ROADM ADD | node=%s channel=%s wavelength=%.2fnm egress=%s",
                request.node_id,
                channel.channel_id,
                wavelength_nm,
                egress_link,
            )
            return channel

    def drop_wavelength(self, request: RoadmOperationRequest) -> OpticalChannel:
        """Drop an ingress wavelength at ROADM Node B (either new A->B or re-routing A->C)."""
        with self._state.lock:
            self._validate_roadm_node(request.node_id)
            wavelength_nm = self._state.validate_wavelength(request.wavelength_nm)
            ingress_link = request.ingress_link or "LINK-A-B"

            if ingress_link != "LINK-A-B":
                raise InvalidRoutingError(
                    f"Invalid ingress link '{ingress_link}' for ROADM drop at '{request.node_id}'. "
                    "ROADM drop must receive from 'LINK-A-B'."
                )

            existing = self._state.channels.get(request.channel_id)
            if existing is not None:
                if existing.wavelength_nm != wavelength_nm:
                    raise InvalidRoutingError(
                        f"Channel '{request.channel_id}' uses {existing.wavelength_nm} nm, "
                        f"cannot drop mismatched wavelength {wavelength_nm} nm."
                    )
                if ingress_link not in existing.route_links:
                    raise InvalidRoutingError(
                        f"Channel '{request.channel_id}' does not traverse '{ingress_link}'."
                    )
                existing.destination_node = request.node_id
                existing.route_links = [ingress_link]
                existing.roadm_action = RoadmActionType.DROP
                existing.updated_at = datetime.now(timezone.utc)
                self._state.evaluate_channel_health(existing)
                self._state.sync_topology_allocations()
                logger.info(
                    "ROADM DROP (reconfigured) | node=%s channel=%s wavelength=%.2fnm",
                    request.node_id,
                    existing.channel_id,
                    wavelength_nm,
                )
                return existing

            self._ensure_link_ready(ingress_link, wavelength_nm)
            tx_power = self._state.config.nominal_telemetry.tx_output_power_dbm
            rx_power = self._state.compute_nominal_rx_power([ingress_link], tx_power)
            osnr_db = self._state.compute_nominal_osnr([ingress_link])

            channel = OpticalChannel(
                channel_id=request.channel_id,
                wavelength_nm=wavelength_nm,
                source_node="NODE-A",
                destination_node=request.node_id,
                route_links=[ingress_link],
                roadm_action=RoadmActionType.DROP,
                tx_power_dbm=tx_power,
                rx_power_dbm=rx_power,
                osnr_db=osnr_db,
            )
            self._state.channels[channel.channel_id] = channel
            self._state.sync_topology_allocations()
            logger.info(
                "ROADM DROP | node=%s channel=%s wavelength=%.2fnm ingress=%s",
                request.node_id,
                channel.channel_id,
                wavelength_nm,
                ingress_link,
            )
            return channel

    def pass_through_wavelength(self, request: RoadmOperationRequest) -> OpticalChannel:
        """Route a wavelength transparently through ROADM Node B from LINK-A-B to LINK-B-C."""
        with self._state.lock:
            self._validate_roadm_node(request.node_id)
            wavelength_nm = self._state.validate_wavelength(request.wavelength_nm)
            ingress_link = request.ingress_link or "LINK-A-B"
            egress_link = request.egress_link or "LINK-B-C"

            if ingress_link == egress_link:
                raise InvalidRoutingError(
                    f"Invalid ROADM pass-through: ingress and egress link cannot be identical ('{ingress_link}')."
                )
            if ingress_link != "LINK-A-B" or egress_link != "LINK-B-C":
                raise InvalidRoutingError(
                    f"Invalid ROADM pass-through route '{ingress_link}' -> '{egress_link}'. "
                    "Supported pass-through path is 'LINK-A-B' -> 'LINK-B-C'."
                )

            existing = self._state.channels.get(request.channel_id)
            if existing is not None:
                if existing.wavelength_nm != wavelength_nm:
                    raise InvalidRoutingError(
                        f"Channel '{request.channel_id}' uses {existing.wavelength_nm} nm, "
                        f"cannot pass-through mismatched wavelength {wavelength_nm} nm."
                    )
                self._ensure_link_ready(
                    ingress_link, wavelength_nm, exclude_channel_id=existing.channel_id
                )
                self._ensure_link_ready(
                    egress_link, wavelength_nm, exclude_channel_id=existing.channel_id
                )
                existing.source_node = "NODE-A"
                existing.destination_node = "NODE-C"
                existing.route_links = [ingress_link, egress_link]
                existing.roadm_action = RoadmActionType.PASS_THROUGH
                existing.updated_at = datetime.now(timezone.utc)
                self._state.evaluate_channel_health(existing)
                self._state.sync_topology_allocations()
                logger.info(
                    "ROADM PASS_THROUGH (updated) | node=%s channel=%s wavelength=%.2fnm",
                    request.node_id,
                    existing.channel_id,
                    wavelength_nm,
                )
                return existing

            self._ensure_link_ready(ingress_link, wavelength_nm)
            self._ensure_link_ready(egress_link, wavelength_nm)

            tx_power = self._state.config.nominal_telemetry.tx_output_power_dbm
            route = [ingress_link, egress_link]
            rx_power = self._state.compute_nominal_rx_power(route, tx_power)
            osnr_db = self._state.compute_nominal_osnr(route)

            channel = OpticalChannel(
                channel_id=request.channel_id,
                wavelength_nm=wavelength_nm,
                source_node="NODE-A",
                destination_node="NODE-C",
                route_links=route,
                roadm_action=RoadmActionType.PASS_THROUGH,
                tx_power_dbm=tx_power,
                rx_power_dbm=rx_power,
                osnr_db=osnr_db,
            )
            self._state.channels[channel.channel_id] = channel
            self._state.sync_topology_allocations()
            logger.info(
                "ROADM PASS_THROUGH | node=%s channel=%s wavelength=%.2fnm route=%s->%s",
                request.node_id,
                channel.channel_id,
                wavelength_nm,
                ingress_link,
                egress_link,
            )
            return channel
