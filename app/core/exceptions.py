"""Custom domain exceptions for the optical network simulator."""


class OpticalSimulatorError(Exception):
    """Base exception for all simulator domain errors."""

    status_code: int = 400
    error_code: str = "SIMULATOR_ERROR"

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


class ResourceNotFoundError(OpticalSimulatorError):
    """Raised when a device, link, or channel does not exist."""

    status_code = 404
    error_code = "RESOURCE_NOT_FOUND"


class InvalidWavelengthError(OpticalSimulatorError):
    """Raised when a requested wavelength is unsupported or invalid."""

    status_code = 422
    error_code = "INVALID_WAVELENGTH"


class DuplicateChannelError(OpticalSimulatorError):
    """Raised when a channel ID or wavelength conflicts on a constrained resource."""

    status_code = 409
    error_code = "DUPLICATE_CHANNEL"


class InvalidRoutingError(OpticalSimulatorError):
    """Raised when a ROADM or transport path configuration is invalid."""

    status_code = 400
    error_code = "INVALID_ROUTING"


class LinkUnavailableError(OpticalSimulatorError):
    """Raised when provisioning or routing cannot proceed on a DOWN link."""

    status_code = 409
    error_code = "LINK_UNAVAILABLE"


class InvalidFaultOperationError(OpticalSimulatorError):
    """Raised when an invalid fault injection or recovery request is made."""

    status_code = 400
    error_code = "INVALID_FAULT_OPERATION"
