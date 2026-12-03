"""Data models for optical wavelengths, channels, provisioning, and ROADM routing."""

from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field


class ChannelStatus(str, Enum):
    """Operational state of an optical wavelength channel."""

    UP = "UP"
    DEGRADED = "DEGRADED"
    DOWN = "DOWN"


class RoadmActionType(str, Enum):
    """Supported ROADM switching actions at Node B."""

    ADD = "ADD"
    DROP = "DROP"
    PASS_THROUGH = "PASS_THROUGH"


class ChannelFaultType(str, Enum):
    """Fault conditions that may affect a simulated optical channel."""

    FIBRE_CUT = "FIBRE_CUT"
    SIGNAL_LOSS = "SIGNAL_LOSS"
    LOW_POWER = "LOW_POWER"
    DEGRADED_OSNR = "DEGRADED_OSNR"


class OpticalChannel(BaseModel):
    """Represents a provisioned DWDM optical channel across the simulated topology."""

    channel_id: str
    wavelength_nm: float
    source_node: str
    destination_node: str
    route_links: list[str]
    roadm_action: Optional[RoadmActionType] = None
    status: ChannelStatus = ChannelStatus.UP
    tx_power_dbm: float
    rx_power_dbm: float
    osnr_db: float
    active_faults: list[ChannelFaultType] = Field(default_factory=list)
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class ChannelProvisionRequest(BaseModel):
    """Request payload for provisioning an optical wavelength channel."""

    channel_id: str = Field(..., min_length=1, max_length=64, examples=["CH-01"])
    wavelength_nm: float = Field(..., gt=0, examples=[1550.12])
    source_node: str = Field(default="NODE-A", examples=["NODE-A"])
    destination_node: str = Field(default="NODE-C", examples=["NODE-C"])
    tx_power_dbm: Optional[float] = Field(default=None, examples=[0.0])


class RoadmOperationRequest(BaseModel):
    """Request payload for ROADM add, drop, or pass-through configuration."""

    channel_id: str = Field(..., min_length=1, max_length=64, examples=["CH-ROADM-01"])
    wavelength_nm: float = Field(..., gt=0, examples=[1550.92])
    node_id: str = Field(default="NODE-B", examples=["NODE-B"])
    ingress_link: Optional[str] = Field(default=None, examples=["LINK-A-B"])
    egress_link: Optional[str] = Field(default=None, examples=["LINK-B-C"])


class FaultDegradationRequest(BaseModel):
    """Request payload for injecting signal degradation faults on a channel."""

    channel_id: str = Field(..., min_length=1, max_length=64, examples=["CH-01"])
    fault_type: ChannelFaultType
    rx_power_dbm: Optional[float] = Field(default=None, examples=[-24.0])
    osnr_db: Optional[float] = Field(default=None, examples=[12.0])
