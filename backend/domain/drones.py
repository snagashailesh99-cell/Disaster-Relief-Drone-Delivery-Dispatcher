"""Abstract Drone hierarchy demonstrating OOP abstraction, inheritance, polymorphism, and encapsulation."""

from __future__ import annotations

import math
from abc import ABC, abstractmethod
from typing import Any, Optional

from backend.domain.enums import DroneStatus, DroneType, WeatherCondition
from backend.domain.exceptions import (
    BatteryRangeExceededError,
    DroneUnavailableError,
    InsufficientPayloadError,
    InvalidOperationError,
    WeatherConstraintError,
)
from backend.domain.models import Coordinate


class Drone(ABC):
    """Abstract base class for all autonomous relief delivery drones."""

    SAFETY_RESERVE_PCT: float = 10.0

    def __init__(
        self,
        drone_id: str,
        name: str,
        home_base_id: str,
        position: Coordinate,
        battery_pct: float = 100.0,
        status: DroneStatus = DroneStatus.AVAILABLE,
        current_payload_kg: float = 0.0,
        cycles_completed: int = 0,
        total_distance_km: float = 0.0,
        active_mission_id: Optional[str] = None,
        max_payload_override: Optional[float] = None,
        max_range_override: Optional[float] = None,
        cruise_speed_override: Optional[float] = None,
    ) -> None:
        if not drone_id.strip() or not name.strip():
            raise InvalidOperationError("Drone ID and name cannot be empty.")
        battery_pct = float(battery_pct)
        if not (0.0 <= battery_pct <= 100.0):
            raise InvalidOperationError(
                f"Battery percentage must be between 0 and 100, got {battery_pct}."
            )
        if max_payload_override is not None and float(max_payload_override) <= 0:
            raise InvalidOperationError("max_payload_kg must be greater than 0.")
        if max_range_override is not None and float(max_range_override) <= 0:
            raise InvalidOperationError("max_range_km must be greater than 0.")
        if cruise_speed_override is not None and float(cruise_speed_override) <= 0:
            raise InvalidOperationError("cruise_speed_km_per_tick must be greater than 0.")

        self.drone_id = drone_id.strip()
        self.name = name.strip()
        self.home_base_id = home_base_id.strip()

        # Optional subclass spec overrides for custom fleet registrations
        self._max_payload_override = (
            round(float(max_payload_override), 2) if max_payload_override is not None else None
        )
        self._max_range_override = (
            round(float(max_range_override), 2) if max_range_override is not None else None
        )
        self._cruise_speed_override = (
            round(float(cruise_speed_override), 2) if cruise_speed_override is not None else None
        )

        # Encapsulated mutable operational state
        self._position = position
        self._battery_pct = round(battery_pct, 2)
        self._status = DroneStatus(status) if isinstance(status, str) else status
        self._current_payload_kg = round(max(0.0, float(current_payload_kg)), 2)
        self._cycles_completed = max(0, int(cycles_completed))
        self._total_distance_km = round(max(0.0, float(total_distance_km)), 2)
        self._active_mission_id = active_mission_id

    # --- Encapsulated read-only properties ---

    @property
    def position(self) -> Coordinate:
        return self._position

    @property
    def battery_pct(self) -> float:
        return self._battery_pct

    @property
    def status(self) -> DroneStatus:
        return self._status

    @property
    def current_payload_kg(self) -> float:
        return self._current_payload_kg

    @property
    def cycles_completed(self) -> int:
        return self._cycles_completed

    @property
    def total_distance_km(self) -> float:
        return self._total_distance_km

    @property
    def active_mission_id(self) -> Optional[str]:
        return self._active_mission_id

    # --- Abstract polymorphic contract ---

    @property
    @abstractmethod
    def drone_type(self) -> DroneType:
        """Concrete airframe type identifier."""

    @property
    @abstractmethod
    def cruise_speed_km_per_tick(self) -> float:
        """Nominal cruising speed in km per simulation tick."""

    @property
    @abstractmethod
    def max_payload_kg(self) -> float:
        """Maximum safe payload mass in kilograms."""

    @property
    @abstractmethod
    def max_range_km(self) -> float:
        """Maximum round-trip range in kilometers at full charge."""

    @property
    @abstractmethod
    def base_drain_per_km(self) -> float:
        """Baseline battery consumption percentage per km with zero payload."""

    @property
    @abstractmethod
    def weather_tolerance(self) -> tuple[WeatherCondition, ...]:
        """Supported operating weather conditions."""

    @abstractmethod
    def calculate_battery_drain(
        self,
        distance_km: float,
        payload_kg: float,
        weather: WeatherCondition = WeatherCondition.CLEAR,
    ) -> float:
        """Calculate battery percentage consumed for a leg of flight."""

    @abstractmethod
    def calculate_effective_speed(
        self,
        payload_kg: float,
        weather: WeatherCondition = WeatherCondition.CLEAR,
    ) -> float:
        """Calculate effective speed in km/tick accounting for load and weather."""

    # --- Concrete template validation & shared helpers ---

    def validate_mission(
        self,
        distance_km: float,
        payload_kg: float,
        weather: WeatherCondition = WeatherCondition.CLEAR,
    ) -> float:
        """Validate operational constraints and return total round-trip battery % required."""
        if self._status != DroneStatus.AVAILABLE:
            raise DroneUnavailableError(
                f"Drone {self.drone_id} ({self.name}) is currently {self._status.value} and unavailable."
            )
        if payload_kg > self.max_payload_kg:
            raise InsufficientPayloadError(
                f"Payload {payload_kg:.1f} kg exceeds {self.name}'s max capacity "
                f"of {self.max_payload_kg:.1f} kg."
            )
        if weather not in self.weather_tolerance:
            allowed = ", ".join(w.value for w in self.weather_tolerance)
            raise WeatherConstraintError(
                f"{self.name} ({self.drone_type.value}) cannot fly in {weather.value} conditions "
                f"(allowed: {allowed})."
            )
        round_trip_km = 2.0 * distance_km
        if round_trip_km > self.max_range_km:
            raise BatteryRangeExceededError(
                f"Round-trip distance {round_trip_km:.1f} km exceeds {self.name}'s "
                f"max range of {self.max_range_km:.1f} km."
            )
        outbound_drain = self.calculate_battery_drain(distance_km, payload_kg, weather)
        return_drain = self.calculate_battery_drain(distance_km, 0.0, weather)
        total_battery = round(outbound_drain + return_drain, 2)
        if self._battery_pct - total_battery < self.SAFETY_RESERVE_PCT:
            raise BatteryRangeExceededError(
                f"Mission requires {total_battery:.1f}% battery (+{self.SAFETY_RESERVE_PCT:.0f}% reserve), "
                f"but {self.name} only has {self._battery_pct:.1f}%."
            )
        return total_battery

    def estimate_remaining_range_km(
        self,
        payload_kg: float = 0.0,
        weather: WeatherCondition = WeatherCondition.CLEAR,
    ) -> float:
        """Estimate safe remaining one-way flight distance above safety reserve."""
        usable_pct = max(0.0, self._battery_pct - self.SAFETY_RESERVE_PCT)
        if usable_pct <= 0.0:
            return 0.0
        drain_weather = weather if weather in self.weather_tolerance else WeatherCondition.CLEAR
        drain_per_km = self.calculate_battery_drain(1.0, payload_kg, drain_weather)
        if drain_per_km <= 0.0:
            return self.max_range_km
        return round(min(self.max_range_km, usable_pct / drain_per_km), 1)

    def estimate_outbound_eta_ticks(
        self,
        distance_km: float,
        payload_kg: float,
        weather: WeatherCondition = WeatherCondition.CLEAR,
    ) -> int:
        """Estimate integer simulation ticks required for the outbound delivery leg."""
        if distance_km <= 1e-6:
            return 0
        speed = self.calculate_effective_speed(payload_kg, weather)
        return max(1, int(math.ceil(distance_km / speed)))

    # --- Validated state mutators ---

    def set_position(self, new_position: Coordinate, distance_moved_km: float = 0.0) -> None:
        self._position = new_position
        if distance_moved_km > 0:
            self._total_distance_km = round(self._total_distance_km + distance_moved_km, 2)

    def set_status(self, new_status: DroneStatus) -> None:
        self._status = new_status

    def set_active_mission(self, mission_id: Optional[str]) -> None:
        self._active_mission_id = mission_id

    def increment_cycles(self) -> None:
        self._cycles_completed += 1

    def load_payload(self, weight_kg: float) -> None:
        if weight_kg < 0:
            raise InvalidOperationError("Payload weight cannot be negative.")
        if weight_kg > self.max_payload_kg:
            raise InsufficientPayloadError(
                f"Cannot load {weight_kg:.1f} kg onto {self.name} (max {self.max_payload_kg:.1f} kg)."
            )
        self._current_payload_kg = round(weight_kg, 2)

    def unload_payload(self) -> None:
        self._current_payload_kg = 0.0

    def consume_battery(self, amount_pct: float) -> None:
        if amount_pct < 0:
            raise InvalidOperationError("Battery consumption cannot be negative.")
        self._battery_pct = round(max(0.0, self._battery_pct - amount_pct), 2)

    def recharge_step(self, amount_pct: float = 25.0) -> bool:
        """Advance battery recharge by amount_pct; returns True when fully charged."""
        if self._status in (DroneStatus.EN_ROUTE, DroneStatus.DELIVERING, DroneStatus.RETURNING):
            raise DroneUnavailableError(f"Cannot recharge {self.name} while airborne.")
        self._battery_pct = round(min(100.0, self._battery_pct + amount_pct), 2)
        if self._battery_pct >= 100.0:
            self._status = DroneStatus.AVAILABLE
            return True
        self._status = DroneStatus.CHARGING
        return False

    def recharge_full(self) -> None:
        if self._status in (DroneStatus.EN_ROUTE, DroneStatus.DELIVERING, DroneStatus.RETURNING):
            raise DroneUnavailableError(f"Cannot fast-charge {self.name} while airborne.")
        if self._status == DroneStatus.MAINTENANCE:
            raise DroneUnavailableError(
                f"Cannot recharge {self.name} while in maintenance. Exit maintenance first."
            )
        self._battery_pct = 100.0
        self._status = DroneStatus.AVAILABLE

    def start_charging(self) -> None:
        if self._status in (DroneStatus.EN_ROUTE, DroneStatus.DELIVERING, DroneStatus.RETURNING):
            raise DroneUnavailableError(f"Cannot begin charging {self.name} while airborne.")
        if self._status == DroneStatus.MAINTENANCE:
            raise DroneUnavailableError(
                f"Cannot charge {self.name} while in maintenance. Exit maintenance first."
            )
        if self._battery_pct >= 100.0:
            self._status = DroneStatus.AVAILABLE
        else:
            self._status = DroneStatus.CHARGING

    def toggle_maintenance(self) -> DroneStatus:
        if self._status in (DroneStatus.EN_ROUTE, DroneStatus.DELIVERING, DroneStatus.RETURNING):
            raise DroneUnavailableError(
                f"Cannot toggle maintenance on {self.name} while in {self._status.value} state."
            )
        if self._status == DroneStatus.MAINTENANCE:
            self._status = DroneStatus.AVAILABLE
        else:
            self._status = DroneStatus.MAINTENANCE
        return self._status

    def to_dict(self) -> dict[str, Any]:
        return {
            "drone_id": self.drone_id,
            "name": self.name,
            "drone_type": self.drone_type.value,
            "home_base_id": self.home_base_id,
            "position": self._position.to_dict(),
            "battery_pct": self._battery_pct,
            "status": self._status.value,
            "current_payload_kg": self._current_payload_kg,
            "max_payload_kg": self.max_payload_kg,
            "max_range_km": self.max_range_km,
            "cruise_speed_km_per_tick": self.cruise_speed_km_per_tick,
            "base_drain_per_km": self.base_drain_per_km,
            "weather_tolerance": [w.value for w in self.weather_tolerance],
            "estimated_range_km": self.estimate_remaining_range_km(self._current_payload_kg),
            "cycles_completed": self._cycles_completed,
            "total_distance_km": self._total_distance_km,
            "active_mission_id": self._active_mission_id,
            "max_payload_override": self._max_payload_override,
            "max_range_override": self._max_range_override,
            "cruise_speed_override": self._cruise_speed_override,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Drone:
        """Factory method reconstructing the appropriate concrete Drone subclass."""
        dtype = DroneType(data["drone_type"])
        subclass_map: dict[DroneType, type[Drone]] = {
            DroneType.FIXED_WING: FixedWingDrone,
            DroneType.MULTI_ROTOR: MultiRotorDrone,
            DroneType.HEAVY_LIFT: HeavyLiftDrone,
        }
        target_cls = subclass_map[dtype]
        return target_cls(
            drone_id=data["drone_id"],
            name=data["name"],
            home_base_id=data["home_base_id"],
            position=Coordinate.from_dict(data["position"]),
            battery_pct=float(data.get("battery_pct", 100.0)),
            status=DroneStatus(data.get("status", DroneStatus.AVAILABLE.value)),
            current_payload_kg=float(data.get("current_payload_kg", 0.0)),
            cycles_completed=int(data.get("cycles_completed", 0)),
            total_distance_km=float(data.get("total_distance_km", 0.0)),
            active_mission_id=data.get("active_mission_id"),
            max_payload_override=data.get("max_payload_override"),
            max_range_override=data.get("max_range_override"),
            cruise_speed_override=data.get("cruise_speed_override"),
        )


class FixedWingDrone(Drone):
    """Long-range, high-speed aerodynamic drone suited for urgent light cargo and storms."""

    _WEATHER_DRAIN: dict[WeatherCondition, float] = {
        WeatherCondition.CLEAR: 1.00,
        WeatherCondition.WINDY: 1.12,
        WeatherCondition.STORM: 1.30,
    }
    _WEATHER_SPEED: dict[WeatherCondition, float] = {
        WeatherCondition.CLEAR: 1.00,
        WeatherCondition.WINDY: 0.93,
        WeatherCondition.STORM: 0.84,
    }

    @property
    def drone_type(self) -> DroneType:
        return DroneType.FIXED_WING

    @property
    def cruise_speed_km_per_tick(self) -> float:
        return self._cruise_speed_override if self._cruise_speed_override is not None else 14.0

    @property
    def max_payload_kg(self) -> float:
        return self._max_payload_override if self._max_payload_override is not None else 6.0

    @property
    def max_range_km(self) -> float:
        return self._max_range_override if self._max_range_override is not None else 140.0

    @property
    def base_drain_per_km(self) -> float:
        return 0.55

    @property
    def weather_tolerance(self) -> tuple[WeatherCondition, ...]:
        return (WeatherCondition.CLEAR, WeatherCondition.WINDY, WeatherCondition.STORM)

    def calculate_battery_drain(
        self,
        distance_km: float,
        payload_kg: float,
        weather: WeatherCondition = WeatherCondition.CLEAR,
    ) -> float:
        factor = self._WEATHER_DRAIN.get(weather, 1.35)
        payload_factor = 1.0 + 0.04 * max(0.0, payload_kg)
        return round(distance_km * self.base_drain_per_km * payload_factor * factor, 2)

    def calculate_effective_speed(
        self,
        payload_kg: float,
        weather: WeatherCondition = WeatherCondition.CLEAR,
    ) -> float:
        weather_factor = self._WEATHER_SPEED.get(weather, 0.75)
        load_factor = max(0.65, 1.0 - 0.015 * max(0.0, payload_kg))
        return round(max(4.0, self.cruise_speed_km_per_tick * load_factor * weather_factor), 2)


class MultiRotorDrone(Drone):
    """Agile VTOL quadrotor balanced for medium payloads in urban/short-range sectors."""

    _WEATHER_DRAIN: dict[WeatherCondition, float] = {
        WeatherCondition.CLEAR: 1.00,
        WeatherCondition.WINDY: 1.25,
    }
    _WEATHER_SPEED: dict[WeatherCondition, float] = {
        WeatherCondition.CLEAR: 1.00,
        WeatherCondition.WINDY: 0.82,
    }

    @property
    def drone_type(self) -> DroneType:
        return DroneType.MULTI_ROTOR

    @property
    def cruise_speed_km_per_tick(self) -> float:
        return self._cruise_speed_override if self._cruise_speed_override is not None else 8.5

    @property
    def max_payload_kg(self) -> float:
        return self._max_payload_override if self._max_payload_override is not None else 12.0

    @property
    def max_range_km(self) -> float:
        return self._max_range_override if self._max_range_override is not None else 75.0

    @property
    def base_drain_per_km(self) -> float:
        return 1.05

    @property
    def weather_tolerance(self) -> tuple[WeatherCondition, ...]:
        return (WeatherCondition.CLEAR, WeatherCondition.WINDY)

    def calculate_battery_drain(
        self,
        distance_km: float,
        payload_kg: float,
        weather: WeatherCondition = WeatherCondition.CLEAR,
    ) -> float:
        factor = self._WEATHER_DRAIN.get(weather, 1.45)
        payload_factor = 1.0 + 0.055 * max(0.0, payload_kg)
        return round(distance_km * self.base_drain_per_km * payload_factor * factor, 2)

    def calculate_effective_speed(
        self,
        payload_kg: float,
        weather: WeatherCondition = WeatherCondition.CLEAR,
    ) -> float:
        weather_factor = self._WEATHER_SPEED.get(weather, 0.70)
        load_factor = max(0.60, 1.0 - 0.02 * max(0.0, payload_kg))
        return round(max(3.0, self.cruise_speed_km_per_tick * load_factor * weather_factor), 2)


class HeavyLiftDrone(Drone):
    """High-capacity cargo octocopter for clean water canisters and bulk rations."""

    _WEATHER_DRAIN: dict[WeatherCondition, float] = {
        WeatherCondition.CLEAR: 1.00,
        WeatherCondition.WINDY: 1.15,
        WeatherCondition.STORM: 1.35,
    }
    _WEATHER_SPEED: dict[WeatherCondition, float] = {
        WeatherCondition.CLEAR: 1.00,
        WeatherCondition.WINDY: 0.90,
        WeatherCondition.STORM: 0.80,
    }

    @property
    def drone_type(self) -> DroneType:
        return DroneType.HEAVY_LIFT

    @property
    def cruise_speed_km_per_tick(self) -> float:
        return self._cruise_speed_override if self._cruise_speed_override is not None else 6.5

    @property
    def max_payload_kg(self) -> float:
        return self._max_payload_override if self._max_payload_override is not None else 25.0

    @property
    def max_range_km(self) -> float:
        return self._max_range_override if self._max_range_override is not None else 65.0

    @property
    def base_drain_per_km(self) -> float:
        return 1.20

    @property
    def weather_tolerance(self) -> tuple[WeatherCondition, ...]:
        return (WeatherCondition.CLEAR, WeatherCondition.WINDY, WeatherCondition.STORM)

    def calculate_battery_drain(
        self,
        distance_km: float,
        payload_kg: float,
        weather: WeatherCondition = WeatherCondition.CLEAR,
    ) -> float:
        factor = self._WEATHER_DRAIN.get(weather, 1.45)
        payload_factor = 1.0 + 0.03 * max(0.0, payload_kg)
        return round(distance_km * self.base_drain_per_km * payload_factor * factor, 2)

    def calculate_effective_speed(
        self,
        payload_kg: float,
        weather: WeatherCondition = WeatherCondition.CLEAR,
    ) -> float:
        weather_factor = self._WEATHER_SPEED.get(weather, 0.72)
        load_factor = max(0.65, 1.0 - 0.01 * max(0.0, payload_kg))
        return round(max(2.5, self.cruise_speed_km_per_tick * load_factor * weather_factor), 2)
