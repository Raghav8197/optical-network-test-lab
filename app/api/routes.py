"""FastAPI route definitions for the Optical Network Test Automation Lab."""

from __future__ import annotations

from datetime import datetime, timezone
from fastapi import APIRouter, Depends, Query, Request, status

from app.api.auth import verify_api_key
from app.models.channel import (
    ChannelProvisionRequest,
    FaultDegradationRequest,
    RoadmOperationRequest,
)
from app.services.fault_manager import FaultManagerService
from app.services.monitoring import MonitoringService
from app.services.network_state import OpticalNetworkState
from app.services.provisioning import ProvisioningService
from app.services.roadm import RoadmService


router = APIRouter()


def get_state(request: Request) -> OpticalNetworkState:
    """Retrieve the shared simulator state from FastAPI app state."""
    return request.app.state.network_state


@router.get("/health", tags=["Health"])
def health_check(state: OpticalNetworkState = Depends(get_state)) -> dict:
    """Return simulator health and topology summary (unauthenticated)."""
    return {
        "status": "healthy",
        "simulator": state.config.simulator_info["name"],
        "version": state.config.simulator_info["version"],
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "devices_count": len(state.devices),
        "links_count": len(state.links),
        "active_channels_count": len(state.channels),
    }


@router.get(
    "/devices",
    tags=["Devices"],
    dependencies=[Depends(verify_api_key)],
)
def list_devices(state: OpticalNetworkState = Depends(get_state)) -> dict:
    """List all simulated optical devices and fibre links."""
    return {
        "devices": [d.model_dump(mode="json") for d in state.devices.values()],
        "links": [lk.model_dump(mode="json") for lk in state.links.values()],
    }


@router.get(
    "/devices/{device_id}/status",
    tags=["Devices"],
    dependencies=[Depends(verify_api_key)],
)
def get_device_status(
    device_id: str, state: OpticalNetworkState = Depends(get_state)
) -> dict:
    """Retrieve operational status and active channels for a single device."""
    device = state.get_device(device_id)
    connected_links = [
        lk.model_dump(mode="json")
        for lk in state.links.values()
        if lk.source_device == device_id or lk.target_device == device_id
    ]
    return {
        "device": device.model_dump(mode="json"),
        "connected_links": connected_links,
    }


@router.post(
    "/channels/provision",
    status_code=status.HTTP_201_CREATED,
    tags=["Provisioning"],
    dependencies=[Depends(verify_api_key)],
)
def provision_channel(
    payload: ChannelProvisionRequest,
    state: OpticalNetworkState = Depends(get_state),
) -> dict:
    """Provision a new optical wavelength channel."""
    service = ProvisioningService(state)
    channel = service.provision_channel(payload)
    return {
        "message": f"Channel '{channel.channel_id}' provisioned successfully.",
        "channel": channel.model_dump(mode="json"),
    }


@router.delete(
    "/channels/{channel_id}",
    tags=["Provisioning"],
    dependencies=[Depends(verify_api_key)],
)
def remove_channel(
    channel_id: str,
    state: OpticalNetworkState = Depends(get_state),
) -> dict:
    """De-provision and delete an existing optical wavelength channel."""
    service = ProvisioningService(state)
    return service.remove_channel(channel_id)


@router.get(
    "/channels",
    tags=["Provisioning"],
    dependencies=[Depends(verify_api_key)],
)
def list_channels(state: OpticalNetworkState = Depends(get_state)) -> dict:
    """List all currently provisioned optical channels."""
    service = ProvisioningService(state)
    channels = service.list_channels()
    return {
        "count": len(channels),
        "channels": [ch.model_dump(mode="json") for ch in channels],
    }


@router.get(
    "/channels/availability",
    tags=["Provisioning"],
    dependencies=[Depends(verify_api_key)],
)
def check_wavelength_availability(
    wavelength_nm: float = Query(..., gt=0),
    source_node: str = Query(default="NODE-A"),
    destination_node: str = Query(default="NODE-C"),
    state: OpticalNetworkState = Depends(get_state),
) -> dict:
    """Check whether a wavelength is supported and available along a route."""
    service = ProvisioningService(state)
    return service.check_availability(wavelength_nm, source_node, destination_node)


@router.get(
    "/monitoring/{device_id}",
    tags=["Monitoring"],
    dependencies=[Depends(verify_api_key)],
)
def get_device_monitoring(
    device_id: str,
    state: OpticalNetworkState = Depends(get_state),
) -> dict:
    """Return optical input/output power (dBm), OSNR (dB), and threshold status."""
    service = MonitoringService(state)
    return service.get_device_monitoring(device_id)


@router.post(
    "/roadm/add",
    status_code=status.HTTP_201_CREATED,
    tags=["ROADM"],
    dependencies=[Depends(verify_api_key)],
)
def roadm_add(
    payload: RoadmOperationRequest,
    state: OpticalNetworkState = Depends(get_state),
) -> dict:
    """Perform a ROADM wavelength ADD operation at Node B."""
    service = RoadmService(state)
    channel = service.add_wavelength(payload)
    return {
        "message": f"ROADM ADD configured for channel '{channel.channel_id}'.",
        "channel": channel.model_dump(mode="json"),
    }


@router.post(
    "/roadm/drop",
    tags=["ROADM"],
    dependencies=[Depends(verify_api_key)],
)
def roadm_drop(
    payload: RoadmOperationRequest,
    state: OpticalNetworkState = Depends(get_state),
) -> dict:
    """Perform a ROADM wavelength DROP operation at Node B."""
    service = RoadmService(state)
    channel = service.drop_wavelength(payload)
    return {
        "message": f"ROADM DROP configured for channel '{channel.channel_id}'.",
        "channel": channel.model_dump(mode="json"),
    }


@router.post(
    "/roadm/pass-through",
    tags=["ROADM"],
    dependencies=[Depends(verify_api_key)],
)
def roadm_pass_through(
    payload: RoadmOperationRequest,
    state: OpticalNetworkState = Depends(get_state),
) -> dict:
    """Perform a ROADM wavelength PASS-THROUGH operation at Node B."""
    service = RoadmService(state)
    channel = service.pass_through_wavelength(payload)
    return {
        "message": f"ROADM PASS_THROUGH configured for channel '{channel.channel_id}'.",
        "channel": channel.model_dump(mode="json"),
    }


@router.post(
    "/faults/disconnect/{link_id}",
    tags=["Fault Injection"],
    dependencies=[Depends(verify_api_key)],
)
def disconnect_link(
    link_id: str,
    state: OpticalNetworkState = Depends(get_state),
) -> dict:
    """Simulate a fibre disconnection on the specified link."""
    service = FaultManagerService(state)
    return service.disconnect_link(link_id)


@router.post(
    "/faults/restore/{link_id}",
    tags=["Fault Injection"],
    dependencies=[Depends(verify_api_key)],
)
def restore_link(
    link_id: str,
    state: OpticalNetworkState = Depends(get_state),
) -> dict:
    """Restore a disconnected fibre link and re-evaluate affected channels."""
    service = FaultManagerService(state)
    return service.restore_link(link_id)


@router.post(
    "/faults/degrade",
    tags=["Fault Injection"],
    dependencies=[Depends(verify_api_key)],
)
def inject_channel_fault(
    payload: FaultDegradationRequest,
    state: OpticalNetworkState = Depends(get_state),
) -> dict:
    """Inject LOW_POWER, DEGRADED_OSNR, or SIGNAL_LOSS onto a channel."""
    service = FaultManagerService(state)
    return service.inject_channel_fault(payload)


@router.post(
    "/faults/clear/{channel_id}",
    tags=["Fault Injection"],
    dependencies=[Depends(verify_api_key)],
)
def clear_channel_faults(
    channel_id: str,
    state: OpticalNetworkState = Depends(get_state),
) -> dict:
    """Clear channel-level signal degradation faults."""
    service = FaultManagerService(state)
    return service.clear_channel_faults(channel_id)


@router.get(
    "/alarms",
    tags=["Alarms"],
    dependencies=[Depends(verify_api_key)],
)
def list_alarms(
    active_only: bool = Query(default=False),
    state: OpticalNetworkState = Depends(get_state),
) -> dict:
    """Retrieve simulator alarms (all or active-only)."""
    service = FaultManagerService(state)
    alarms = service.list_alarms(active_only=active_only)
    return {
        "count": len(alarms),
        "alarms": [a.model_dump(mode="json") for a in alarms],
    }


@router.post(
    "/simulator/reset",
    tags=["Simulator Control"],
    dependencies=[Depends(verify_api_key)],
)
def reset_simulator(state: OpticalNetworkState = Depends(get_state)) -> dict:
    """Reset the simulator to its initial clean baseline state."""
    state.reset()
    return {"message": "Simulator state reset to baseline."}
