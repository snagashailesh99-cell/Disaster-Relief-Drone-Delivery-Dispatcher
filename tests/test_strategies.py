"""Unit tests for the Strategy Pattern dispatchers."""

from __future__ import annotations

from backend.domain.drones import FixedWingDrone, HeavyLiftDrone, MultiRotorDrone
from backend.domain.enums import PriorityLevel, SupplyType
from backend.domain.models import Coordinate, DeliveryRequest, SupplyPackage
from backend.strategies.dispatch_strategy import (
    BalancedScoreDispatcher,
    CandidateAssignment,
    NearestAvailableDispatcher,
    UrgencyFirstDispatcher,
)


def _make_request(req_id: str, priority: PriorityLevel, created_tick: int, weight: float) -> DeliveryRequest:
    return DeliveryRequest(
        request_id=req_id,
        zone_id="DZ-01",
        destination=Coordinate(30, 30),
        package=SupplyPackage(SupplyType.MEDICAL_KIT, weight),
        priority=priority,
        created_tick=created_tick,
    )


def test_urgency_first_prioritization_and_selection() -> None:
    strat = UrgencyFirstDispatcher()
    reqs = [
        _make_request("R-LOW", PriorityLevel.LOW, 0, 2.0),
        _make_request("R-CRIT", PriorityLevel.CRITICAL, 5, 3.0),
        _make_request("R-HIGH", PriorityLevel.HIGH, 1, 4.0),
    ]
    ordered = strat.prioritize_requests(reqs, current_tick=10)
    assert [r.request_id for r in ordered] == ["R-CRIT", "R-HIGH", "R-LOW"]

    slow_close = MultiRotorDrone("MR-1", "Close", "BASE-ALPHA", Coordinate(20, 20), 90.0)
    fast_far = FixedWingDrone("FW-1", "Fast", "BASE-ALPHA", Coordinate(0, 0), 90.0)
    candidates = [
        CandidateAssignment(slow_close, reqs[1], distance_km=10.0, estimated_battery_pct=20.0, eta_ticks=4),
        CandidateAssignment(fast_far, reqs[1], distance_km=25.0, estimated_battery_pct=18.0, eta_ticks=2),
    ]
    winner = strat.select_drone(reqs[1], candidates)
    assert winner.drone.drone_id == "FW-1"


def test_nearest_available_prioritization_and_selection() -> None:
    strat = NearestAvailableDispatcher()
    reqs = [
        _make_request("R-NEW-CRIT", PriorityLevel.CRITICAL, 4, 2.0),
        _make_request("R-OLD-LOW", PriorityLevel.LOW, 0, 2.0),
    ]
    ordered = strat.prioritize_requests(reqs, current_tick=6)
    assert [r.request_id for r in ordered] == ["R-OLD-LOW", "R-NEW-CRIT"]

    close_drone = MultiRotorDrone("MR-1", "Close", "BASE-ALPHA", Coordinate(28, 28), 80.0)
    fast_far = FixedWingDrone("FW-1", "Far", "BASE-ALPHA", Coordinate(0, 0), 95.0)
    candidates = [
        CandidateAssignment(close_drone, reqs[0], distance_km=8.0, estimated_battery_pct=22.0, eta_ticks=3),
        CandidateAssignment(fast_far, reqs[0], distance_km=28.0, estimated_battery_pct=20.0, eta_ticks=2),
    ]
    winner = strat.select_drone(reqs[0], candidates)
    assert winner.drone.drone_id == "MR-1"


def test_balanced_score_preserves_heavy_lift_capacity_and_prevents_starvation() -> None:
    strat = BalancedScoreDispatcher()
    old_low = _make_request("R-OLD-LOW", PriorityLevel.LOW, created_tick=0, weight=4.0)
    fresh_med = _make_request("R-NEW-MED", PriorityLevel.MEDIUM, created_tick=20, weight=4.0)
    # At tick 20: old_low score = 1*25 + 20*3 = 85; fresh_med = 2*25 + 0 = 50
    ordered = strat.prioritize_requests([fresh_med, old_low], current_tick=20)
    assert ordered[0].request_id == "R-OLD-LOW"

    # For a 5 kg load, FixedWing (max 6 kg) should outscore HeavyLift (max 25 kg) at equal ETA/bat/dist
    req_light = _make_request("R-LIGHT", PriorityLevel.HIGH, 0, 5.0)
    fw = FixedWingDrone("FW-1", "RightSize", "BASE-ALPHA", Coordinate(10, 10), 90.0)
    hl = HeavyLiftDrone("HL-1", "Oversized", "BASE-ALPHA", Coordinate(10, 10), 90.0)
    candidates = [
        CandidateAssignment(hl, req_light, distance_km=15.0, estimated_battery_pct=30.0, eta_ticks=3),
        CandidateAssignment(fw, req_light, distance_km=15.0, estimated_battery_pct=30.0, eta_ticks=3),
    ]
    winner = strat.select_drone(req_light, candidates)
    assert winner.drone.drone_id == "FW-1"
    assert winner.score > 0
