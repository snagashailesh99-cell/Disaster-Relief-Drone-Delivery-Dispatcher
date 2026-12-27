"""Unit tests for OOP domain models, ABC enforcement, polymorphism, and encapsulation."""

from __future__ import annotations

import pytest

from backend.domain.drones import Drone, FixedWingDrone, HeavyLiftDrone, MultiRotorDrone
from backend.domain.enums import (
    DroneStatus,
    MissionStatus,
    PriorityLevel,
    SupplyType,
    WeatherCondition,
    ZoneType,
)
from backend.domain.exceptions import (
    BatteryRangeExceededError,
    DroneUnavailableError,
    InsufficientPayloadError,
    InvalidOperationError,
    WeatherConstraintError,
)
from backend.domain.models import Coordinate, DeliveryRequest, SupplyPackage, Zone
from backend.strategies.dispatch_strategy import DispatchStrategy


def test_abstract_base_classes_cannot_be_instantiated() -> None:
    with pytest.raises(TypeError):
        Drone(
            drone_id="D-X",
            name="Abstract",
            home_base_id="BASE-ALPHA",
            position=Coordinate(10, 10),
        )  # type: ignore[abstract]

    with pytest.raises(TypeError):
        DispatchStrategy()  # type: ignore[abstract]


def test_polymorphic_drone_specs_and_calculations() -> None:
    pos = Coordinate(20, 20)
    fw = FixedWingDrone("FW-1", "Falcon", "BASE-ALPHA", pos, battery_pct=100.0)
    mr = MultiRotorDrone("MR-1", "Kestrel", "BASE-ALPHA", pos, battery_pct=100.0)
    hl = HeavyLiftDrone("HL-1", "Atlas", "BASE-ALPHA", pos, battery_pct=100.0)

    # Speed hierarchy: FixedWing > MultiRotor > HeavyLift
    assert fw.calculate_effective_speed(4.0, WeatherCondition.CLEAR) > mr.calculate_effective_speed(
        4.0, WeatherCondition.CLEAR
    )
    assert mr.calculate_effective_speed(4.0, WeatherCondition.CLEAR) > hl.calculate_effective_speed(
        4.0, WeatherCondition.CLEAR
    )

    # Payload hierarchy: HeavyLift > MultiRotor > FixedWing
    assert hl.max_payload_kg > mr.max_payload_kg > fw.max_payload_kg

    # Range hierarchy: FixedWing > MultiRotor > HeavyLift
    assert fw.max_range_km > mr.max_range_km > hl.max_range_km

    # FixedWing consumes less battery per km than MultiRotor for light cargo
    assert fw.calculate_battery_drain(20.0, 3.0, WeatherCondition.CLEAR) < mr.calculate_battery_drain(
        20.0, 3.0, WeatherCondition.CLEAR
    )

    # Windy weather increases drain compared to clear weather
    assert mr.calculate_battery_drain(10.0, 4.0, WeatherCondition.WINDY) > mr.calculate_battery_drain(
        10.0, 4.0, WeatherCondition.CLEAR
    )


def test_drone_validate_mission_constraints() -> None:
    pos = Coordinate(0, 0)
    fw = FixedWingDrone("FW-1", "Falcon", "BASE-ALPHA", pos, battery_pct=100.0)
    mr = MultiRotorDrone("MR-1", "Kestrel", "BASE-ALPHA", pos, battery_pct=100.0)

    with pytest.raises(InsufficientPayloadError):
        fw.validate_mission(distance_km=10.0, payload_kg=10.0, weather=WeatherCondition.CLEAR)

    with pytest.raises(WeatherConstraintError):
        mr.validate_mission(distance_km=10.0, payload_kg=4.0, weather=WeatherCondition.STORM)

    with pytest.raises(BatteryRangeExceededError):
        mr.validate_mission(distance_km=50.0, payload_kg=2.0, weather=WeatherCondition.CLEAR)

    low_fw = FixedWingDrone("FW-2", "LowBat", "BASE-ALPHA", pos, battery_pct=15.0)
    with pytest.raises(BatteryRangeExceededError):
        low_fw.validate_mission(distance_km=20.0, payload_kg=2.0, weather=WeatherCondition.CLEAR)

    mr.toggle_maintenance()
    with pytest.raises(DroneUnavailableError):
        mr.validate_mission(distance_km=5.0, payload_kg=2.0, weather=WeatherCondition.CLEAR)


def test_drone_encapsulation_and_state_serialization() -> None:
    with pytest.raises(InvalidOperationError):
        FixedWingDrone("FW-BAD", "Bad", "BASE-ALPHA", Coordinate(0, 0), battery_pct=150.0)

    hl = HeavyLiftDrone("HL-1", "Atlas", "BASE-ALPHA", Coordinate(10, 20), battery_pct=80.0)
    hl.load_payload(12.5)
    assert hl.current_payload_kg == 12.5
    with pytest.raises(InsufficientPayloadError):
        hl.load_payload(40.0)

    data = hl.to_dict()
    reconstructed = Drone.from_dict(data)
    assert isinstance(reconstructed, HeavyLiftDrone)
    assert reconstructed.drone_id == hl.drone_id
    assert reconstructed.battery_pct == 80.0
    assert reconstructed.current_payload_kg == 12.5


def test_coordinate_and_supply_package_validation() -> None:
    with pytest.raises(InvalidOperationError):
        Coordinate(-5, 50)
    with pytest.raises(InvalidOperationError):
        Coordinate(50, 120)
    with pytest.raises(InvalidOperationError):
        SupplyPackage(supply_type=SupplyType.MEDICAL_KIT, weight_kg=0.0)
    with pytest.raises(InvalidOperationError):
        SupplyPackage(supply_type=SupplyType.RATIONS, weight_kg=2.0, quantity=0)

    a = Coordinate(0, 0)
    b = Coordinate(10, 0)
    next_pos, moved = a.step_towards(b, 4.0)
    assert next_pos.x == pytest.approx(4.0)
    assert moved == pytest.approx(4.0)
    arrived, moved_end = next_pos.step_towards(b, 10.0)
    assert arrived.x == pytest.approx(10.0)
    assert moved_end == pytest.approx(6.0)


def test_zone_segment_circle_intersection() -> None:
    nfz = Zone(
        zone_id="NFZ-T",
        name="Test Hazard",
        zone_type=ZoneType.NO_FLY,
        location=Coordinate(50, 50),
        radius_km=10.0,
        active=True,
    )
    assert nfz.segment_intersects(Coordinate(0, 50), Coordinate(100, 50)) is True
    assert nfz.segment_intersects(Coordinate(0, 0), Coordinate(100, 0)) is False
    # Tangent distance exactly 10 km from center
    assert nfz.segment_intersects(Coordinate(0, 60), Coordinate(100, 60)) is True
    # Inactive zone never blocks routes
    nfz.active = False
    assert nfz.segment_intersects(Coordinate(0, 50), Coordinate(100, 50)) is False


def test_delivery_request_lifecycle_rules() -> None:
    req = DeliveryRequest(
        request_id="REQ-T1",
        zone_id="DZ-01",
        destination=Coordinate(25, 25),
        package=SupplyPackage(SupplyType.MEDICAL_KIT, 3.0),
        priority=PriorityLevel.HIGH,
    )
    req.assign("DRN-FW1", "MSN-001")
    assert req.status == MissionStatus.IN_FLIGHT
    with pytest.raises(InvalidOperationError):
        req.assign("DRN-MR1", "MSN-002")

    req.mark_completed()
    with pytest.raises(InvalidOperationError):
        req.cancel()
    with pytest.raises(InvalidOperationError):
        req.update_priority(PriorityLevel.CRITICAL)
