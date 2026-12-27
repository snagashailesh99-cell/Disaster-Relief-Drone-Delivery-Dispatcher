"""Custom domain exceptions for dispatch validation and constraints."""


class DispatchError(Exception):
    """Base exception for all drone dispatch domain rule violations."""

    code: str = "DISPATCH_ERROR"

    def __init__(self, detail: str, code: str | None = None) -> None:
        self.detail = detail
        if code is not None:
            self.code = code
        super().__init__(detail)


class InsufficientPayloadError(DispatchError):
    """Raised when a supply package exceeds a drone's payload capacity."""

    code = "INSUFFICIENT_PAYLOAD"


class BatteryRangeExceededError(DispatchError):
    """Raised when a mission exceeds a drone's range or safe battery reserve."""

    code = "BATTERY_RANGE_EXCEEDED"


class NoEligibleDroneError(DispatchError):
    """Raised when no drone in the fleet can safely satisfy a relief request."""

    code = "NO_ELIGIBLE_DRONE"


class DroneUnavailableError(DispatchError):
    """Raised when attempting to dispatch or service a busy/unavailable drone."""

    code = "DRONE_UNAVAILABLE"


class NoFlyZoneViolationError(DispatchError):
    """Raised when a direct flight path intersects an active no-fly zone."""

    code = "NO_FLY_ZONE_VIOLATION"


class WeatherConstraintError(DispatchError):
    """Raised when destination weather exceeds a drone's operating tolerance."""

    code = "WEATHER_CONSTRAINT"


class InvalidOperationError(DispatchError):
    """Raised when a requested domain state transition or input is invalid."""

    code = "INVALID_OPERATION"
