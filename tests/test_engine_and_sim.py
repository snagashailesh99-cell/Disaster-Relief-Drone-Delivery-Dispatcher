"""Integration tests for DispatchEngine rules, simulation lifecycle, KPIs, and SQLite persistence."""

from __future__ import annotations

from pathlib import Path

import pytest

from backend.domain.enums import (
    DroneStatus,
    DroneType,
    MissionStatus,
    PriorityLevel,
    SupplyType,
    WeatherCondition,
)
from backend.domain.exceptions import (
    BatteryRangeExceededError,
    DroneUnavailableError,
    InsufficientPayloadError,
    NoEligibleDroneError,
    NoFlyZoneViolationError,
    WeatherConstraintError,
)
from backend.persistence.repository import SQLiteRepository
from backend.services.dispatch_engine import DispatchEngine


def test_seed_auto_dispatch_assigns_majority_of_requests(engine: DispatchEngine) -> None:
    result = engine.auto_dispatch_all("balanced_score")
    assert len(result["dispatched"]) == 5
    assert len(result["unassigned"]) == 2
    kpis = engine.get_kpis()
    assert kpis["active_missions"] == 5
    assert kpis["pending_requests"] == 2


def test_manual_override_enforces_domain_exceptions(engine: DispatchEngine) -> None:
    # REQ-103 is 18.0 kg clean water -> FixedWing max is 6.0 kg
    with pytest.raises(InsufficientPayloadError):
        engine.manual_assign("REQ-103", "DRN-FW1")

    # REQ-102 is in STORM zone DZ-03 -> MultiRotor cannot fly in STORM
    with pytest.raises(WeatherConstraintError):
        engine.manual_assign("REQ-102", "DRN-MR2")

    # REQ-104 at DZ-05 (68, 40) from Alpha (20, 78) passes straight through active NFZ-01/NFZ-02
    with pytest.raises(NoFlyZoneViolationError):
        engine.manual_assign("REQ-104", "DRN-MR1")

    # BatteryRangeExceededError: put a fresh low-battery drone at BASE-ALPHA and assign DZ-02
    low_drone = engine.register_drone(
        name="LowBat-7",
        drone_type=DroneType.MULTI_ROTOR,
        home_base_id="BASE-ALPHA",
        battery_pct=20.0,
    )
    with pytest.raises(BatteryRangeExceededError):
        engine.manual_assign("REQ-101", low_drone.drone_id)

    # Maintenance makes drone unavailable
    engine.toggle_maintenance("DRN-FW1")
    with pytest.raises(DroneUnavailableError):
        engine.manual_assign("REQ-101", "DRN-FW1")


def test_dispatch_request_raises_no_eligible_drone_when_overweight(engine: DispatchEngine) -> None:
    req = engine.create_request(
        zone_id="DZ-01",
        supply_type=SupplyType.CLEAN_WATER,
        weight_kg=35.0,
        priority=PriorityLevel.CRITICAL,
    )
    with pytest.raises(NoEligibleDroneError):
        engine.dispatch_request(req.request_id)


def test_simulation_full_delivery_return_and_charging(engine: DispatchEngine) -> None:
    mission = engine.manual_assign("REQ-101", "DRN-FW1")
    assert engine.drones["DRN-FW1"].status == DroneStatus.EN_ROUTE

    # Step enough ticks for outbound delivery + return to base
    saw_delivery = False
    saw_return = False
    for _ in range(12):
        step = engine.step_simulation(1)
        if "REQ-101" in step["completed_deliveries"]:
            saw_delivery = True
        if "DRN-FW1" in step["returned_drones"]:
            saw_return = True
            break

    assert saw_delivery is True
    assert saw_return is True
    assert engine.requests["REQ-101"].status == MissionStatus.COMPLETED
    assert engine.missions[mission.mission_id].status == MissionStatus.COMPLETED
    assert engine.drones["DRN-FW1"].cycles_completed == 1
    assert engine.drones["DRN-FW1"].current_payload_kg == 0.0
    assert engine.get_kpis()["delivered_payload_kg"] == pytest.approx(4.5)

    # Recharge cycle
    engine.recharge_drone("DRN-FW1", instant=False)
    assert engine.drones["DRN-FW1"].status == DroneStatus.CHARGING
    engine.step_simulation(2)
    assert engine.drones["DRN-FW1"].battery_pct == 100.0
    assert engine.drones["DRN-FW1"].status == DroneStatus.AVAILABLE


def test_cancel_in_flight_request_recalls_drone(engine: DispatchEngine) -> None:
    mission = engine.manual_assign("REQ-101", "DRN-FW1")
    engine.step_simulation(1)
    assert engine.drones["DRN-FW1"].status == DroneStatus.EN_ROUTE

    engine.cancel_request("REQ-101")
    assert engine.requests["REQ-101"].status == MissionStatus.CANCELLED
    assert engine.missions[mission.mission_id].status == MissionStatus.CANCELLED
    assert engine.drones["DRN-FW1"].status == DroneStatus.RETURNING
    assert engine.drones["DRN-FW1"].current_payload_kg == 0.0

    # Complete recall to base
    engine.step_simulation(4)
    assert engine.drones["DRN-FW1"].status == DroneStatus.AVAILABLE


def test_sqlite_persistence_survives_engine_reload(db_path: Path) -> None:
    repo1 = SQLiteRepository(db_path)
    eng1 = DispatchEngine(repo1, auto_seed=True)
    eng1.set_strategy("urgency_first")
    eng1.register_drone("Phoenix-9", DroneType.FIXED_WING, "BASE-ALPHA", battery_pct=99.0)
    eng1.update_zone("DZ-01", weather=WeatherCondition.WINDY)
    eng1.auto_dispatch_all("urgency_first")
    eng1.step_simulation(2)
    saved_tick = eng1.tick
    saved_drones = len(eng1.drones)
    repo1.close()

    # Open a brand-new engine pointing at the same SQLite DB
    repo2 = SQLiteRepository(db_path)
    eng2 = DispatchEngine(repo2, auto_seed=True)
    assert eng2.tick == saved_tick
    assert eng2.active_strategy_key == "urgency_first"
    assert len(eng2.drones) == saved_drones
    assert eng2.zones["DZ-01"].weather == WeatherCondition.WINDY
    assert len(eng2.missions) > 0
    repo2.close()
