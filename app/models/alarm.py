"""Data models for optical network alarms (LOS, low power, degraded OSNR)."""

from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field


class AlarmType(str, Enum):
    """Supported simulated optical alarm categories."""

    LOS = "LOS"
    LOW_OPTICAL_POWER = "LOW_OPTICAL_POWER"
    DEGRADED_OSNR = "DEGRADED_OSNR"
    SIGNAL_LOSS = "SIGNAL_LOSS"


class AlarmSeverity(str, Enum):
    """Alarm severity levels."""

    CRITICAL = "CRITICAL"
    MAJOR = "MAJOR"
    MINOR = "MINOR"


class AlarmStatus(str, Enum):
    """Lifecycle status of an alarm."""

    ACTIVE = "ACTIVE"
    CLEARED = "CLEARED"


class Alarm(BaseModel):
    """Represents a simulated optical alarm raised on a link, device, or channel."""

    alarm_id: str
    alarm_type: AlarmType
    severity: AlarmSeverity
    source_id: str
    source_type: str  # "LINK", "CHANNEL", or "DEVICE"
    description: str
    affected_channels: list[str] = Field(default_factory=list)
    status: AlarmStatus = AlarmStatus.ACTIVE
    raised_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    cleared_at: Optional[datetime] = None
