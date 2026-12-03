"""Data models for optical network devices (DWDM TX, ROADM, DWDM RX) and fibre links."""

from __future__ import annotations

from enum import Enum
from pydantic import BaseModel, Field


class DeviceType(str, Enum):
    """Simulated optical node types."""

    DWDM_TX = "DWDM_TX"
    ROADM = "ROADM"
    DWDM_RX = "DWDM_RX"


class DeviceStatus(str, Enum):
    """Operational status of a simulated network node."""

    UP = "UP"
    DEGRADED = "DEGRADED"
    DOWN = "DOWN"


class LinkStatus(str, Enum):
    """Operational status of a simulated optical fibre span."""

    UP = "UP"
    DOWN = "DOWN"


class OpticalDevice(BaseModel):
    """Represents a simulated optical network node."""

    device_id: str
    name: str
    device_type: DeviceType
    role: str
    location: str
    status: DeviceStatus = DeviceStatus.UP
    active_channel_ids: list[str] = Field(default_factory=list)


class OpticalLink(BaseModel):
    """Represents a simulated directional optical fibre span between two nodes."""

    link_id: str
    source_device: str
    target_device: str
    span_length_km: float
    attenuation_db: float
    status: LinkStatus = LinkStatus.UP
    allocated_wavelengths_nm: list[float] = Field(default_factory=list)
