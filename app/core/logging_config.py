"""Structured logging configuration for the optical network simulator."""

from __future__ import annotations

import logging
from pathlib import Path

from app.core.config import BASE_DIR


LOG_DIR = BASE_DIR / "logs"
LOG_FILE = LOG_DIR / "simulator.log"


def configure_logging(level: int = logging.INFO) -> logging.Logger:
    """Configure root and simulator loggers with console and file handlers.

    Args:
        level: Logging threshold level (default: logging.INFO).

    Returns:
        Configured logger instance for the simulator.
    """
    LOG_DIR.mkdir(parents=True, exist_ok=True)

    logger = logging.getLogger("optical_sim")
    logger.setLevel(level)
    logger.propagate = False

    if not logger.handlers:
        formatter = logging.Formatter(
            fmt="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S",
        )

        file_handler = logging.FileHandler(LOG_FILE, encoding="utf-8")
        file_handler.setLevel(level)
        file_handler.setFormatter(formatter)

        stream_handler = logging.StreamHandler()
        stream_handler.setLevel(level)
        stream_handler.setFormatter(formatter)

        logger.addHandler(file_handler)
        logger.addHandler(stream_handler)

    return logger


def get_logger(name: str) -> logging.Logger:
    """Return a child logger under the optical_sim namespace."""
    configure_logging()
    return logging.getLogger(f"optical_sim.{name}")
