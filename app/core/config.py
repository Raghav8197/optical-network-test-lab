"""Configuration loader for the Optical Network Simulator."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field


BASE_DIR = Path(__file__).resolve().parents[2]
DEFAULT_CONFIG_PATH = BASE_DIR / "config" / "network_config.json"


class ThresholdConfig(BaseModel):
    """Illustrative optical threshold parameters loaded from configuration."""

    input_power_min_dbm: float = Field(default=-18.0)
    input_power_max_dbm: float = Field(default=0.0)
    output_power_min_dbm: float = Field(default=-5.0)
    output_power_max_dbm: float = Field(default=5.0)
    osnr_min_db: float = Field(default=18.0)
    los_power_threshold_dbm: float = Field(default=-35.0)


class NominalTelemetryConfig(BaseModel):
    """Illustrative nominal signal levels used by the simulator."""

    tx_output_power_dbm: float = Field(default=0.0)
    tx_input_power_dbm: float = Field(default=-2.0)
    roadm_input_power_dbm: float = Field(default=-10.0)
    roadm_output_power_dbm: float = Field(default=0.0)
    rx_input_power_dbm: float = Field(default=-10.0)
    rx_output_power_dbm: float = Field(default=-2.0)
    tx_osnr_db: float = Field(default=30.0)
    roadm_osnr_db: float = Field(default=26.0)
    rx_osnr_db: float = Field(default=22.0)
    los_floor_power_dbm: float = Field(default=-50.0)


class SecurityConfig(BaseModel):
    """API authentication settings for the simulated REST interface."""

    api_key: str = Field(default="optical-lab-dev-key")
    auth_enabled: bool = Field(default=True)


class NetworkConfig(BaseModel):
    """Root configuration model parsed from network_config.json."""

    simulator_info: dict[str, str]
    security: SecurityConfig
    supported_wavelengths_nm: list[float]
    thresholds: ThresholdConfig
    nominal_telemetry: NominalTelemetryConfig
    devices: list[dict[str, Any]]
    links: list[dict[str, Any]]


def load_network_config(config_path: Path | None = None) -> NetworkConfig:
    """Load and validate the simulator JSON configuration file.

    Args:
        config_path: Optional override path for the JSON configuration file.

    Returns:
        Validated NetworkConfig instance.
    """
    resolved_path = config_path or Path(
        os.environ.get("OPTICAL_SIM_CONFIG", str(DEFAULT_CONFIG_PATH))
    )
    with resolved_path.open("r", encoding="utf-8") as handle:
        raw_data = json.load(handle)
    return NetworkConfig(**raw_data)
