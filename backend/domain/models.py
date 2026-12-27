"""Domain value objects and entities using dataclasses and encapsulation."""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any, Optional

from backend.domain.enums import (
    MissionStatus,
    PriorityLevel,
    SupplyType,
    WeatherCondition,
    ZoneType,
)
from backend.domain.exceptions import InvalidOperationError


GRID_MIN = 0.0
GRID_MAX = 100.0


@dataclass
class Coordinate:
    """2D operational coordinate in kilometers within the 100x100 sector grid."""

    x: float
    y: float

    def __post_init__(self) -> None:
        self.x = round(float(self.x), 3)
        self.y = round(float(self.y), 3)
        if not (GRID_MIN <= self.x <= GRID_MAX and GRID_MIN <= self.y <= GRID_MAX):
            raise InvalidOperationError(
                f"Coordinate ({self.x}, {self.y}) is outside the "
                f"[{GRID_MIN}, {GRID_MAX}] km operational sector."
            )

    def distance_to(self, other: Coordinate) -> float:
        """Euclidean distance in kilometers to another coordinate."""
        return math.hypot(self.x - other.x, self.y - other.y)

    def step_towards(self, target: Coordinate, max_step_km: float) -> tuple[Coordinate, float]:
        """Advance toward target by up to max_step_km; returns (new_pos, distance_moved)."""
        if max_step_km < 0:
            raise InvalidOperationError("Step distance cannot be negative.")
        dist = self.distance_to(target)
        if dist <= 1e-6 or max_step_km == 0:
            return Coordinate(self.x, self.y), 0.0
        if dist <= max_step_km:
            return Coordinate(target.x, target.y), dist
        ratio = max_step_km / dist
        next_x = max(GRID_MIN, min(GRID_MAX, self.x + (target.x - self.x) * ratio))
        next_y = max(GRID_MIN, min(GRID_MAX, self.y + (target.y - self.y) * ratio))
        return Coordinate(next_x, next_y), max_step_km

    def to_dict(self) -> dict[str, float]:
        return {"x": round(self.x, 2), "y": round(self.y, 2)}

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Coordinate:
        return cls(x=float(data["x"]), y=float(data["y"]))


@dataclass
class SupplyPackage:
    """Emergency supply payload with validated weight and quantity."""

    supply_type: SupplyType
    weight_kg: float
    quantity: int = 1
    description: str = ""

    def __post_init__(self) -> None:
        if isinstance(self.supply_type, str):
            self.supply_type = SupplyType(self.supply_type)
        self.weight_kg = round(float(self.weight_kg), 2)
        self.quantity = int(self.quantity)
        if self.weight_kg <= 0:
            raise InvalidOperationError("Supply package weight must be greater than 0 kg.")
        if self.quantity < 1:
            raise InvalidOperationError("Supply package quantity must be at least 1.")

    def to_dict(self) -> dict[str, Any]:
        return {
            "supply_type": self.supply_type.value,
            "weight_kg": self.weight_kg,
            "quantity": self.quantity,
            "description": self.description,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> SupplyPackage:
        return cls(
            supply_type=SupplyType(data["supply_type"]),
            weight_kg=float(data["weight_kg"]),
            quantity=int(data.get("quantity", 1)),
            description=str(data.get("description", "")),
        )


@dataclass
class Zone:
    """Geographic zone representing a base, drop zone, or no-fly hazard area."""

    zone_id: str
    name: str
    zone_type: ZoneType
    location: Coordinate
    radius_km: float = 4.0
    weather: WeatherCondition = WeatherCondition.CLEAR
    active: bool = True
    notes: str = ""

    def __post_init__(self) -> None:
        if isinstance(self.zone_type, str):
            self.zone_type = ZoneType(self.zone_type)
        if isinstance(self.weather, str):
            self.weather = WeatherCondition(self.weather)
        self.radius_km = round(float(self.radius_km), 2)
        if self.radius_km <= 0:
            raise InvalidOperationError("Zone radius must be greater than 0 km.")
        if not self.zone_id.strip() or not self.name.strip():
            raise InvalidOperationError("Zone ID and name cannot be empty.")

    def contains_point(self, coord: Coordinate) -> bool:
        """Return True if the coordinate falls inside an active zone."""
        if not self.active:
            return False
        return self.location.distance_to(coord) <= self.radius_km

    def segment_intersects(self, a: Coordinate, b: Coordinate) -> bool:
        """Exact line-segment to circle intersection test for no-fly routing."""
        if not self.active:
            return False
        dx = b.x - a.x
        dy = b.y - a.y
        seg_len_sq = dx * dx + dy * dy
        if seg_len_sq <= 1e-12:
            return self.contains_point(a)
        # Project zone center onto infinite line AB, clamped to segment [0, 1]
        t = ((self.location.x - a.x) * dx + (self.location.y - a.y) * dy) / seg_len_sq
        t = max(0.0, min(1.0, t))
        closest_x = a.x + t * dx
        closest_y = a.y + t * dy
        dist = math.hypot(self.location.x - closest_x, self.location.y - closest_y)
        return dist <= self.radius_km

    def to_dict(self) -> dict[str, Any]:
        return {
            "zone_id": self.zone_id,
            "name": self.name,
            "zone_type": self.zone_type.value,
            "location": self.location.to_dict(),
            "radius_km": self.radius_km,
            "weather": self.weather.value,
            "active": self.active,
            "notes": self.notes,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Zone:
        return cls(
            zone_id=data["zone_id"],
            name=data["name"],
            zone_type=ZoneType(data["zone_type"]),
            location=Coordinate.from_dict(data["location"]),
            radius_km=float(data.get("radius_km", 4.0)),
            weather=WeatherCondition(data.get("weather", WeatherCondition.CLEAR.value)),
            active=bool(data.get("active", True)),
            notes=str(data.get("notes", "")),
        )


@dataclass
class DeliveryRequest:
    """Emergency supply request awaiting or undergoing autonomous delivery."""

    request_id: str
    zone_id: str
    destination: Coordinate
    package: SupplyPackage
    priority: PriorityLevel
    status: MissionStatus = MissionStatus.PENDING
    assigned_drone_id: Optional[str] = None
    mission_id: Optional[str] = None
    created_tick: int = 0
    notes: str = ""

    def __post_init__(self) -> None:
        if isinstance(self.priority, str):
            self.priority = PriorityLevel(self.priority)
        if isinstance(self.status, str):
            self.status = MissionStatus(self.status)

    def update_priority(self, new_priority: PriorityLevel) -> None:
        """Update request priority if it has not been finalized."""
        if self.status in (MissionStatus.COMPLETED, MissionStatus.CANCELLED):
            raise InvalidOperationError(
                f"Cannot reprioritize request {self.request_id} with status {self.status.value}."
            )
        self.priority = new_priority

    def assign(self, drone_id: str, mission_id: str) -> None:
        """Transition a pending request into an active assigned flight."""
        if self.status != MissionStatus.PENDING:
            raise InvalidOperationError(
                f"Request {self.request_id} is {self.status.value} and cannot be assigned."
            )
        self.assigned_drone_id = drone_id
        self.mission_id = mission_id
        self.status = MissionStatus.IN_FLIGHT

    def mark_completed(self) -> None:
        """Mark request delivered at destination."""
        if self.status == MissionStatus.CANCELLED:
            raise InvalidOperationError(
                f"Cancelled request {self.request_id} cannot be marked completed."
            )
        self.status = MissionStatus.COMPLETED

    def cancel(self) -> None:
        """Cancel a pending or in-flight request."""
        if self.status in (MissionStatus.COMPLETED, MissionStatus.CANCELLED):
            raise InvalidOperationError(
                f"Request {self.request_id} is already {self.status.value}."
            )
        self.status = MissionStatus.CANCELLED

    def to_dict(self) -> dict[str, Any]:
        return {
            "request_id": self.request_id,
            "zone_id": self.zone_id,
            "destination": self.destination.to_dict(),
            "package": self.package.to_dict(),
            "priority": self.priority.value,
            "status": self.status.value,
            "assigned_drone_id": self.assigned_drone_id,
            "mission_id": self.mission_id,
            "created_tick": self.created_tick,
            "notes": self.notes,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> DeliveryRequest:
        return cls(
            request_id=data["request_id"],
            zone_id=data["zone_id"],
            destination=Coordinate.from_dict(data["destination"]),
            package=SupplyPackage.from_dict(data["package"]),
            priority=PriorityLevel(data["priority"]),
            status=MissionStatus(data.get("status", MissionStatus.PENDING.value)),
            assigned_drone_id=data.get("assigned_drone_id"),
            mission_id=data.get("mission_id"),
            created_tick=int(data.get("created_tick", 0)),
            notes=str(data.get("notes", "")),
        )


@dataclass
class DispatchMission:
    """Tracks an assigned autonomous drone sortie from base to drop zone and back."""

    mission_id: str
    request_id: str
    drone_id: str
    origin_base_id: str
    origin: Coordinate
    destination: Coordinate
    distance_km: float
    estimated_battery_pct: float
    strategy_used: str
    status: MissionStatus = MissionStatus.IN_FLIGHT
    started_tick: int = 0
    eta_ticks: int = 0
    completed_tick: Optional[int] = None
    leg: str = "OUTBOUND"

    def __post_init__(self) -> None:
        if isinstance(self.status, str):
            self.status = MissionStatus(self.status)
        self.distance_km = round(float(self.distance_km), 2)
        self.estimated_battery_pct = round(float(self.estimated_battery_pct), 2)

    def to_dict(self) -> dict[str, Any]:
        return {
            "mission_id": self.mission_id,
            "request_id": self.request_id,
            "drone_id": self.drone_id,
            "origin_base_id": self.origin_base_id,
            "origin": self.origin.to_dict(),
            "destination": self.destination.to_dict(),
            "distance_km": self.distance_km,
            "estimated_battery_pct": self.estimated_battery_pct,
            "strategy_used": self.strategy_used,
            "status": self.status.value,
            "started_tick": self.started_tick,
            "eta_ticks": self.eta_ticks,
            "completed_tick": self.completed_tick,
            "leg": self.leg,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> DispatchMission:
        return cls(
            mission_id=data["mission_id"],
            request_id=data["request_id"],
            drone_id=data["drone_id"],
            origin_base_id=data["origin_base_id"],
            origin=Coordinate.from_dict(data["origin"]),
            destination=Coordinate.from_dict(data["destination"]),
            distance_km=float(data["distance_km"]),
            estimated_battery_pct=float(data["estimated_battery_pct"]),
            strategy_used=str(data["strategy_used"]),
            status=MissionStatus(data.get("status", MissionStatus.IN_FLIGHT.value)),
            started_tick=int(data.get("started_tick", 0)),
            eta_ticks=int(data.get("eta_ticks", 0)),
            completed_tick=data.get("completed_tick"),
            leg=str(data.get("leg", "OUTBOUND")),
        )


@dataclass
class AuditLogEntry:
    """Structured event record for the operations audit trail."""

    log_id: str
    tick: int
    timestamp: str
    event_type: str
    message: str
    entity_id: Optional[str] = None
    severity: str = "INFO"

    def to_dict(self) -> dict[str, Any]:
        return {
            "log_id": self.log_id,
            "tick": self.tick,
            "timestamp": self.timestamp,
            "event_type": self.event_type,
            "message": self.message,
            "entity_id": self.entity_id,
            "severity": self.severity,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> AuditLogEntry:
        return cls(
            log_id=data["log_id"],
            tick=int(data["tick"]),
            timestamp=data["timestamp"],
            event_type=data["event_type"],
            message=data["message"],
            entity_id=data.get("entity_id"),
            severity=data.get("severity", "INFO"),
        )
