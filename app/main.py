"""FastAPI application entrypoint for the Optical Network Test Automation Lab."""

from __future__ import annotations

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.api.routes import router
from app.core.config import load_network_config
from app.core.exceptions import OpticalSimulatorError
from app.core.logging_config import configure_logging
from app.services.network_state import OpticalNetworkState


def create_app() -> FastAPI:
    """Create and configure the FastAPI simulator application."""
    logger = configure_logging()
    config = load_network_config()

    app = FastAPI(
        title=config.simulator_info["name"],
        version=config.simulator_info["version"],
        description=(
            "Simulated three-node DWDM and ROADM optical transport network REST API "
            "for automated testing. Independent software simulation only."
        ),
    )

    app.state.network_state = OpticalNetworkState(config=config)
    app.include_router(router)

    @app.exception_handler(OpticalSimulatorError)
    async def handle_simulator_error(
        request: Request, exc: OpticalSimulatorError
    ) -> JSONResponse:
        logger.warning(
            "Domain error | path=%s code=%s status=%s detail=%s",
            request.url.path,
            exc.error_code,
            exc.status_code,
            exc.message,
        )
        return JSONResponse(
            status_code=exc.status_code,
            content={
                "error_code": exc.error_code,
                "detail": exc.message,
            },
        )

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        logger.warning(
            "Validation error | path=%s errors=%s",
            request.url.path,
            exc.errors(),
        )
        return JSONResponse(
            status_code=422,
            content={
                "error_code": "VALIDATION_ERROR",
                "detail": "Invalid request payload.",
                "errors": exc.errors(),
            },
        )

    logger.info("FastAPI Optical Network Simulator initialized.")
    return app


app = create_app()
