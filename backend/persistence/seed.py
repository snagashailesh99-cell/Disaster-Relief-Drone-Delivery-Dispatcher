"""Seed demo scenario: Cascadia Bay Earthquake & Flood Relief sector."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from backend.domain.drones import Drone, FixedWingDrone, HeavyLiftDrone, MultiRotorDrone
from backend.domain.enums import (
    PriorityLevel,
    SupplyType,
    WeatherCondition,
    ZoneType,
)
from backend.domain.models import (
    AuditLogEntry,
    Coordinate,
    DeliveryRequest,
    SupplyPackage,
    Zone,
)


def build_seed_scenario() -> dict[str, Any]:
    """Construct initial zones, fleet, requests, and opening audit event."""
    zones_list = [
        # Command Bases
        Zone(
            zone_id="BASE-ALPHA",
            name="North Ridge Hub",
            zone_type=ZoneType.BASE,
            location=Coordinate(20, 78),
            radius_km=5.0,
            weather=WeatherCondition.CLEAR,
            notes="Primary northern medical airlift staging pad",
        ),
        Zone(
            zone_id="BASE-BRAVO",
            name="Harbor Command",
            zone_type=ZoneType.BASE,
            location=Coordinate(78, 28),
            radius_km=5.0,
            weather=WeatherCondition.CLEAR,
            notes="Coastal logistics & heavy-cargo depot",
        ),
        # Relief Drop Zones
        Zone(
            zone_id="DZ-01",
            name="St. Jude Field Hospital",
            zone_type=ZoneType.DROP_ZONE,
            location=Coordinate(28, 62),
            radius_km=4.0,
            weather=WeatherCondition.CLEAR,
            notes="High-acuity triage center near northern highway",
        ),
        Zone(
            zone_id="DZ-02",
            name="Riverbend Flood Shelter",
            zone_type=ZoneType.DROP_ZONE,
            location=Coordinate(40, 70),
            radius_km=4.0,
            weather=WeatherCondition.WINDY,
            notes="Displaced residents shelter along flooded levee",
        ),
        Zone(
            zone_id="DZ-03",
            name="Eastside Bridge Camp",
            zone_type=ZoneType.DROP_ZONE,
            location=Coordinate(76, 68),
            radius_km=4.0,
            weather=WeatherCondition.STORM,
            notes="Isolated camp cut off by bridge washout",
        ),
        Zone(
            zone_id="DZ-04",
            name="Old Town Clinic",
            zone_type=ZoneType.DROP_ZONE,
            location=Coordinate(52, 26),
            radius_km=4.0,
            weather=WeatherCondition.CLEAR,
            notes="Community clinic operating on backup generators",
        ),
        Zone(
            zone_id="DZ-05",
            name="Pier 9 Evacuation Dock",
            zone_type=ZoneType.DROP_ZONE,
            location=Coordinate(68, 40),
            radius_km=4.0,
            weather=WeatherCondition.WINDY,
            notes="Maritime evacuation staging pier",
        ),
        Zone(
            zone_id="DZ-06",
            name="Highland Comms Relay",
            zone_type=ZoneType.DROP_ZONE,
            location=Coordinate(86, 84),
            radius_km=4.0,
            weather=WeatherCondition.CLEAR,
            notes="Hilltop emergency repeater tower",
        ),
        # Active No-Fly Hazard Zones
        Zone(
            zone_id="NFZ-01",
            name="Chemical Plume Corridor",
            zone_type=ZoneType.NO_FLY,
            location=Coordinate(48, 52),
            radius_km=9.0,
            weather=WeatherCondition.SEVERE,
            active=True,
            notes="Industrial tank leak advisory — air traffic prohibited",
        ),
        Zone(
            zone_id="NFZ-02",
            name="Collapsed Crane Corridor",
            zone_type=ZoneType.NO_FLY,
            location=Coordinate(66, 56),
            radius_km=6.0,
            weather=WeatherCondition.STORM,
            active=True,
            notes="Debris & rescue helicopter operations below 300 m",
        ),
    ]
    zones = {z.zone_id: z for z in zones_list}

    drones_list: list[Drone] = [
        FixedWingDrone(
            drone_id="DRN-FW1",
            name="Falcon-1",
            home_base_id="BASE-ALPHA",
            position=Coordinate(20, 78),
            battery_pct=96.0,
        ),
        FixedWingDrone(
            drone_id="DRN-FW2",
            name="Albatross-2",
            home_base_id="BASE-BRAVO",
            position=Coordinate(78, 28),
            battery_pct=94.0,
        ),
        MultiRotorDrone(
            drone_id="DRN-MR1",
            name="Kestrel-3",
            home_base_id="BASE-ALPHA",
            position=Coordinate(20, 78),
            battery_pct=92.0,
        ),
        MultiRotorDrone(
            drone_id="DRN-MR2",
            name="Osprey-4",
            home_base_id="BASE-BRAVO",
            position=Coordinate(78, 28),
            battery_pct=90.0,
        ),
        HeavyLiftDrone(
            drone_id="DRN-HL1",
            name="Atlas-5",
            home_base_id="BASE-ALPHA",
            position=Coordinate(20, 78),
            battery_pct=96.0,
        ),
        HeavyLiftDrone(
            drone_id="DRN-HL2",
            name="Titan-6",
            home_base_id="BASE-BRAVO",
            position=Coordinate(78, 28),
            battery_pct=88.0,
        ),
    ]
    drones = {d.drone_id: d for d in drones_list}

    requests_list = [
        DeliveryRequest(
            request_id="REQ-101",
            zone_id="DZ-01",
            destination=zones["DZ-01"].location,
            package=SupplyPackage(
                supply_type=SupplyType.MEDICAL_KIT,
                weight_kg=4.5,
                quantity=2,
                description="Trauma & insulin packs",
            ),
            priority=PriorityLevel.CRITICAL,
            created_tick=0,
            notes="Trauma & insulin packs",
        ),
        DeliveryRequest(
            request_id="REQ-102",
            zone_id="DZ-03",
            destination=zones["DZ-03"].location,
            package=SupplyPackage(
                supply_type=SupplyType.COMMS_GEAR,
                weight_kg=5.2,
                quantity=1,
                description="Satellite uplink kit (Storm zone)",
            ),
            priority=PriorityLevel.CRITICAL,
            created_tick=0,
            notes="Satellite uplink kit (Storm zone)",
        ),
        DeliveryRequest(
            request_id="REQ-103",
            zone_id="DZ-02",
            destination=zones["DZ-02"].location,
            package=SupplyPackage(
                supply_type=SupplyType.CLEAN_WATER,
                weight_kg=18.0,
                quantity=6,
                description="Potable water canisters",
            ),
            priority=PriorityLevel.HIGH,
            created_tick=0,
            notes="Potable water canisters",
        ),
        DeliveryRequest(
            request_id="REQ-104",
            zone_id="DZ-05",
            destination=zones["DZ-05"].location,
            package=SupplyPackage(
                supply_type=SupplyType.RATIONS,
                weight_kg=9.5,
                quantity=4,
                description="Emergency MRE crates",
            ),
            priority=PriorityLevel.HIGH,
            created_tick=0,
            notes="Emergency MRE crates",
        ),
        DeliveryRequest(
            request_id="REQ-105",
            zone_id="DZ-06",
            destination=zones["DZ-06"].location,
            package=SupplyPackage(
                supply_type=SupplyType.MEDICAL_KIT,
                weight_kg=3.8,
                quantity=1,
                description="Long-range defibrillator drop",
            ),
            priority=PriorityLevel.HIGH,
            created_tick=0,
            notes="Long-range defibrillator drop",
        ),
        DeliveryRequest(
            request_id="REQ-106",
            zone_id="DZ-04",
            destination=zones["DZ-04"].location,
            package=SupplyPackage(
                supply_type=SupplyType.CLEAN_WATER,
                weight_kg=10.5,
                quantity=3,
                description="Clinic filtration & water",
            ),
            priority=PriorityLevel.MEDIUM,
            created_tick=0,
            notes="Clinic filtration & water",
        ),
        DeliveryRequest(
            request_id="REQ-107",
            zone_id="DZ-05",
            destination=zones["DZ-05"].location,
            package=SupplyPackage(
                supply_type=SupplyType.COMMS_GEAR,
                weight_kg=4.0,
                quantity=2,
                description="Backup handheld radios",
            ),
            priority=PriorityLevel.LOW,
            created_tick=0,
            notes="Backup handheld radios",
        ),
    ]
    requests = {r.request_id: r for r in requests_list}

    now_iso = datetime.now(timezone.utc).isoformat()
    audit_logs = [
        AuditLogEntry(
            log_id="LOG-0001",
            tick=0,
            timestamp=now_iso,
            event_type="SYSTEM_INIT",
            message=(
                "Cascadia Bay Earthquake & Flood Relief scenario initialized "
                "(2 bases, 6 drop zones, 2 active no-fly corridors, 6 drones, 7 requests)."
            ),
            severity="INFO",
        )
    ]

    return {
        "tick": 0,
        "active_strategy": "balanced_score",
        "counters": {"drone": 7, "request": 108, "mission": 1, "log": 2},
        "zones": zones,
        "drones": drones,
        "requests": requests,
        "missions": {},
        "audit_logs": audit_logs,
    }
