"""API key authentication dependency for the simulated REST interface."""

from __future__ import annotations

import hmac
from fastapi import Header, HTTPException, Request, status


async def verify_api_key(
    request: Request,
    x_api_key: str | None = Header(default=None, alias="X-API-Key"),
) -> None:
    """Validate the X-API-Key header when API authentication is enabled."""
    state = request.app.state.network_state
    security = state.config.security
    if not security.auth_enabled:
        return

    if not x_api_key:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing X-API-Key header.",
        )

    if not hmac.compare_digest(x_api_key, security.api_key):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Invalid API key.",
        )
