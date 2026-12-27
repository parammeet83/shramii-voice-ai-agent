"""Domain errors. The API layer turns these into HTTP responses."""


class ShramiiError(Exception):
    """Base class for expected, explainable failures."""

    code = "error"
    status_code = 400

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


class NotFoundError(ShramiiError):
    code = "not_found"
    status_code = 404


class InvalidPeriodError(ShramiiError):
    """The requested time has no time zone, or does not end after it starts."""

    code = "invalid_period"
    status_code = 422


class SlotUnavailableError(ShramiiError):
    """No suitable technician is free for the requested slot."""

    code = "slot_unavailable"
    status_code = 409


class InvalidStateError(ShramiiError):
    """The record exists but its status does not allow the operation."""

    code = "invalid_state"
    status_code = 409
