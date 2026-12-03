"""Wavelength provisioning service for the simulated DWDM network."""

from __future__ import annotations

from app.core.exceptions import (
    DuplicateChannelError,
    LinkUnavailableError,
)
from app.core.logging_config import get_logger
from app.models.channel import (
    ChannelProvisionRequest,
    OpticalChannel,
    RoadmActionType,
)
from app.models.device import LinkStatus
from app.services.network_state import OpticalNetworkState


logger = get_logger("provisioning")


class ProvisioningService:
    """Handles DWDM wavelength validation, availability checks, provisioning, and removal."""

    def __init__(self, state: OpticalNetworkState) -> None:
        self._state = state

    def check_availability(
        self, wavelength_nm: float, source_node: str = "NODE-A", destination_node: str = "NODE-C"
    ) -> dict:
        """Check whether a wavelength is supported and free along the requested route."""
        with self._state.lock:
            validated_wl = self._state.validate_wavelength(wavelength_nm)
            route_links = self._state.resolve_route(source_node, destination_node)

            link_details = {}
            available = True
            for link_id in route_links:
                link = self._state.get_link(link_id)
                wl_free = self._state.is_wavelength_free_on_link(link_id, validated_wl)
                link_up = link.status == LinkStatus.UP
                if not (wl_free and link_up):
                    available = False
                link_details[link_id] = {
                    "link_status": link.status.value,
                    "wavelength_free": wl_free,
                }

            return {
                "wavelength_nm": validated_wl,
                "source_node": source_node,
                "destination_node": destination_node,
                "route_links": route_links,
                "available": available,
                "links": link_details,
            }

    def provision_channel(self, request: ChannelProvisionRequest) -> OpticalChannel:
        """Provision a new optical wavelength channel across the simulated path."""
        with self._state.lock:
            if request.channel_id in self._state.channels:
                raise DuplicateChannelError(
                    f"Channel ID '{request.channel_id}' is already provisioned."
                )

            wavelength_nm = self._state.validate_wavelength(request.wavelength_nm)
            route_links = self._state.resolve_route(
                request.source_node, request.destination_node
            )

            for link_id in route_links:
                link = self._state.get_link(link_id)
                if link.status == LinkStatus.DOWN:
                    raise LinkUnavailableError(
                        f"Cannot provision channel '{request.channel_id}': "
                        f"link '{link_id}' is currently DOWN."
                    )
                if not self._state.is_wavelength_free_on_link(link_id, wavelength_nm):
                    raise DuplicateChannelError(
                        f"Wavelength {wavelength_nm} nm is already allocated on constrained link '{link_id}'."
                    )

            tx_power = (
                request.tx_power_dbm
                if request.tx_power_dbm is not None
                else self._state.config.nominal_telemetry.tx_output_power_dbm
            )
            rx_power = self._state.compute_nominal_rx_power(route_links, tx_power)
            osnr_db = self._state.compute_nominal_osnr(route_links)

            roadm_action: RoadmActionType | None = None
            if route_links == ["LINK-A-B", "LINK-B-C"]:
                roadm_action = RoadmActionType.PASS_THROUGH
            elif route_links == ["LINK-A-B"]:
                roadm_action = RoadmActionType.DROP
            elif route_links == ["LINK-B-C"]:
                roadm_action = RoadmActionType.ADD

            channel = OpticalChannel(
                channel_id=request.channel_id,
                wavelength_nm=wavelength_nm,
                source_node=request.source_node,
                destination_node=request.destination_node,
                route_links=route_links,
                roadm_action=roadm_action,
                tx_power_dbm=tx_power,
                rx_power_dbm=rx_power,
                osnr_db=osnr_db,
            )

            self._state.channels[channel.channel_id] = channel
            self._state.sync_topology_allocations()

            logger.info(
                "Provisioned channel | id=%s wavelength=%.2fnm route=%s action=%s",
                channel.channel_id,
                channel.wavelength_nm,
                "->".join(channel.route_links),
                channel.roadm_action.value if channel.roadm_action else "NONE",
            )
            return channel

    def remove_channel(self, channel_id: str) -> dict:
        """De-provision and remove an existing wavelength channel."""
        with self._state.lock:
            channel = self._state.get_channel(channel_id)
            del self._state.channels[channel_id]
            self._state.clear_alarms_for_source(channel_id)
            self._state.sync_topology_allocations()

            logger.info(
                "Removed channel | id=%s wavelength=%.2fnm",
                channel.channel_id,
                channel.wavelength_nm,
            )
            return {
                "message": f"Channel '{channel_id}' removed successfully.",
                "channel_id": channel_id,
                "released_wavelength_nm": channel.wavelength_nm,
                "released_links": channel.route_links,
            }

    def list_channels(self) -> list[OpticalChannel]:
        """Return all currently provisioned channels."""
        with self._state.lock:
            return list(self._state.channels.values())
