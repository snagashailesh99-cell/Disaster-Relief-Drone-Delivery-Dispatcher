"""Enumerations for the disaster-relief drone dispatch domain."""

from enum import Enum


class PriorityLevel(str, Enum):
    """Urgency classification for relief delivery requests."""

    CRITICAL = "CRITICAL"
    HIGH = "HIGH"
    MEDIUM = "MEDIUM"
    LOW = "LOW"

    @property
    def weight(self) -> int:
        """Numeric urgency weight used by dispatch prioritization."""
        weights = {
            PriorityLevel.CRITICAL: 4,
            PriorityLevel.HIGH: 3,
            PriorityLevel.MEDIUM: 2,
            PriorityLevel.LOW: 1,
        }
        return weights[self]


class DroneStatus(str, Enum):
    """Operational lifecycle states for autonomous drones."""

    AVAILABLE = "AVAILABLE"
    EN_ROUTE = "EN_ROUTE"
    DELIVERING = "DELIVERING"
    RETURNING = "RETURNING"
    CHARGING = "CHARGING"
    MAINTENANCE = "MAINTENANCE"


class MissionStatus(str, Enum):
    """Lifecycle states for delivery requests and dispatch missions."""

    PENDING = "PENDING"
    ASSIGNED = "ASSIGNED"
    IN_FLIGHT = "IN_FLIGHT"
    COMPLETED = "COMPLETED"
    CANCELLED = "CANCELLED"
    FAILED = "FAILED"


class SupplyType(str, Enum):
    """Categories of emergency relief supplies."""

    MEDICAL_KIT = "MEDICAL_KIT"
    CLEAN_WATER = "CLEAN_WATER"
    RATIONS = "RATIONS"
    COMMS_GEAR = "COMMS_GEAR"


class ZoneType(str, Enum):
    """Classification of regions in the operational coordinate grid."""

    BASE = "BASE"
    DROP_ZONE = "DROP_ZONE"
    NO_FLY = "NO_FLY"


class WeatherCondition(str, Enum):
    """Local weather severity affecting drone flight and battery drain."""

    CLEAR = "CLEAR"
    WINDY = "WINDY"
    STORM = "STORM"
    SEVERE = "SEVERE"


class DroneType(str, Enum):
    """Airframe classes mapped to concrete Drone subclasses."""

    FIXED_WING = "FIXED_WING"
    MULTI_ROTOR = "MULTI_ROTOR"
    HEAVY_LIFT = "HEAVY_LIFT"
