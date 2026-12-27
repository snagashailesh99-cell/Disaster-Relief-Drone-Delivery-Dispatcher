"""Central DispatchEngine orchestrating drones, strategies, constraints, simulation, and persistence."""

from __future__ import annotations

import threading
from datetime import datetime, timezone
from typing import Any, Optional

from backend.domain.drones import Drone, FixedWingDrone, HeavyLiftDrone, MultiRotorDrone
from backend.domain.enums import (
    DroneStatus,
    DroneType,
    MissionStatus,
    PriorityLevel,
    SupplyType,
    WeatherCondition,
    ZoneType,
)
from backend.domain.exceptions import (
    DispatchError,
    DroneUnavailableError,
    InvalidOperationError,
    NoEligibleDroneError,
    NoFlyZoneViolationError,
)
from backend.domain.models import (
    AuditLogEntry,
    Coordinate,
    DeliveryRequest,
    DispatchMission,
    SupplyPackage,
    Zone,
)
from backend.persistence.repository import SQLiteRepository
from backend.persistence.seed import build_seed_scenario
from backend.strategies.dispatch_strategy import (
    STRATEGY_REGISTRY,
    CandidateAssignment,
    get_strategy,
)


class DispatchEngine:
    """Facade coordinating domain rules, pluggable strategies, simulation ticks, and SQLite state."""

    RECHARGE_RATE_PER_TICK = 25.0
    AUTO_CHARGE_THRESHOLD_PCT = 35.0
    MAX_LOG_ENTRIES = 250

    def __init__(self, repository: SQLiteRepository, auto_seed: bool = True) -> None:
        self._lock = threading.RLock()
        self._repo = repository

        self.tick: int = 0
        self.active_strategy_key: str = "balanced_score"
        self._counters: dict[str, int] = {"drone": 1, "request": 101, "mission": 1, "log": 1}
        self.zones: dict[str, Zone] = {}
        self.drones: dict[str, Drone] = {}
        self.requests: dict[str, DeliveryRequest] = {}
        self.missions: dict[str, DispatchMission] = {}
        self.audit_logs: list[AuditLogEntry] = []

        if self._repo.is_empty():
            if auto_seed:
                self.reset_demo_data()
        else:
            self._load_from_repo()

    # --- Internal helpers ---

    def _load_from_repo(self) -> None:
        state = self._repo.load_state()
        self.tick = state["tick"]
        self.active_strategy_key = (
            state["active_strategy"]
            if state["active_strategy"] in STRATEGY_REGISTRY
            else "balanced_score"
        )
        self._counters = {
            "drone": int(state["counters"].get("drone", len(state["drones"]) + 1)),
            "request": int(state["counters"].get("request", 101 + len(state["requests"]))),
            "mission": int(state["counters"].get("mission", len(state["missions"]) + 1)),
            "log": int(state["counters"].get("log", len(state["audit_logs"]) + 1)),
        }
        self.zones = state["zones"]
        self.drones = state["drones"]
        self.requests = state["requests"]
        self.missions = state["missions"]
        self.audit_logs = state["audit_logs"]

    def _persist(self) -> None:
        self._repo.save_state(
            tick=self.tick,
            active_strategy=self.active_strategy_key,
            counters=self._counters,
            zones=self.zones,
            drones=self.drones,
            requests=self.requests,
            missions=self.missions,
            audit_logs=self.audit_logs,
        )

    def _log(
        self,
        event_type: str,
        message: str,
        entity_id: Optional[str] = None,
        severity: str = "INFO",
    ) -> AuditLogEntry:
        seq = self._counters.get("log", 1)
        self._counters["log"] = seq + 1
        entry = AuditLogEntry(
            log_id=f"LOG-{seq:04d}",
            tick=self.tick,
            timestamp=datetime.now(timezone.utc).isoformat(),
            event_type=event_type,
            message=message,
            entity_id=entity_id,
            severity=severity,
        )
        self.audit_logs.append(entry)
        if len(self.audit_logs) > self.MAX_LOG_ENTRIES:
            self.audit_logs = self.audit_logs[-self.MAX_LOG_ENTRIES :]
        return entry

    def _next_id(self, prefix: str, counter_key: str, width: int = 3) -> str:
        val = self._counters.get(counter_key, 1)
        self._counters[counter_key] = val + 1
        return f"{prefix}-{val:0{width}d}"

    def _get_zone_or_404(self, zone_id: str) -> Zone:
        zone = self.zones.get(zone_id)
        if zone is None:
            raise KeyError(f"Zone '{zone_id}' not found.")
        return zone

    def _get_drone_or_404(self, drone_id: str) -> Drone:
        drone = self.drones.get(drone_id)
        if drone is None:
            raise KeyError(f"Drone '{drone_id}' not found.")
        return drone

    def _get_request_or_404(self, request_id: str) -> DeliveryRequest:
        req = self.requests.get(request_id)
        if req is None:
            raise KeyError(f"Request '{request_id}' not found.")
        return req

    # --- Strategy management ---

    def set_strategy(self, strategy_key: str) -> dict[str, str]:
        with self._lock:
            strategy = get_strategy(strategy_key)
            self.active_strategy_key = strategy.key
            self._log(
                "STRATEGY_CHANGED",
                f"Active dispatch strategy switched to {strategy.name} ({strategy.key}).",
                entity_id=strategy.key,
                severity="INFO",
            )
            self._persist()
            return strategy.to_metadata()

    # --- Fleet management ---

    def register_drone(
        self,
        name: str,
        drone_type: DroneType | str,
        home_base_id: str,
        battery_pct: float = 100.0,
        max_payload_kg: Optional[float] = None,
        max_range_km: Optional[float] = None,
        cruise_speed_km_per_tick: Optional[float] = None,
    ) -> Drone:
        with self._lock:
            base = self._get_zone_or_404(home_base_id)
            if base.zone_type != ZoneType.BASE:
                raise InvalidOperationError(
                    f"Zone '{home_base_id}' is a {base.zone_type.value}, not a command BASE."
                )
            dtype = DroneType(drone_type) if isinstance(drone_type, str) else drone_type
            prefix_map = {
                DroneType.FIXED_WING: ("DRN-FW", FixedWingDrone),
                DroneType.MULTI_ROTOR: ("DRN-MR", MultiRotorDrone),
                DroneType.HEAVY_LIFT: ("DRN-HL", HeavyLiftDrone),
            }
            prefix, drone_cls = prefix_map[dtype]
            idx = self._counters.get("drone", 1)
            self._counters["drone"] = idx + 1
            drone_id = f"{prefix}{idx}"
            while drone_id in self.drones:
                idx += 1
                self._counters["drone"] = idx + 1
                drone_id = f"{prefix}{idx}"

            drone = drone_cls(
                drone_id=drone_id,
                name=name,
                home_base_id=base.zone_id,
                position=Coordinate(base.location.x, base.location.y),
                battery_pct=battery_pct,
                max_payload_override=max_payload_kg,
                max_range_override=max_range_km,
                cruise_speed_override=cruise_speed_km_per_tick,
            )
            self.drones[drone.drone_id] = drone
            self._log(
                "DRONE_REGISTERED",
                f"Registered {drone.drone_type.value} drone {drone.name} ({drone.drone_id}) "
                f"at {base.name} ({drone.battery_pct:.0f}% battery).",
                entity_id=drone.drone_id,
                severity="SUCCESS",
            )
            self._persist()
            return drone

    def recharge_drone(self, drone_id: str, instant: bool = False) -> Drone:
        with self._lock:
            drone = self._get_drone_or_404(drone_id)
            if instant:
                drone.recharge_full()
                self._log(
                    "DRONE_CHARGED",
                    f"Fast-charged {drone.name} ({drone.drone_id}) to 100% — AVAILABLE.",
                    entity_id=drone.drone_id,
                    severity="SUCCESS",
                )
            else:
                drone.start_charging()
                if drone.status == DroneStatus.AVAILABLE:
                    self._log(
                        "DRONE_CHARGED",
                        f"{drone.name} ({drone.drone_id}) is already at 100% battery.",
                        entity_id=drone.drone_id,
                        severity="INFO",
                    )
                else:
                    self._log(
                        "DRONE_CHARGING",
                        f"{drone.name} ({drone.drone_id}) placed on charge at {drone.battery_pct:.0f}%.",
                        entity_id=drone.drone_id,
                        severity="INFO",
                    )
            self._persist()
            return drone

    def toggle_maintenance(self, drone_id: str) -> Drone:
        with self._lock:
            drone = self._get_drone_or_404(drone_id)
            new_status = drone.toggle_maintenance()
            severity = "WARNING" if new_status == DroneStatus.MAINTENANCE else "SUCCESS"
            self._log(
                "MAINTENANCE_TOGGLED",
                f"{drone.name} ({drone.drone_id}) status changed to {new_status.value}.",
                entity_id=drone.drone_id,
                severity=severity,
            )
            self._persist()
            return drone

    # --- Request management ---

    def create_request(
        self,
        zone_id: str,
        supply_type: SupplyType | str,
        weight_kg: float,
        priority: PriorityLevel | str,
        quantity: int = 1,
        notes: str = "",
        custom_x: Optional[float] = None,
        custom_y: Optional[float] = None,
    ) -> DeliveryRequest:
        with self._lock:
            zone = self._get_zone_or_404(zone_id)
            if zone.zone_type == ZoneType.NO_FLY:
                raise InvalidOperationError(
                    f"Cannot create a delivery request targeting no-fly zone '{zone.name}'."
                )
            dest = (
                Coordinate(custom_x, custom_y)
                if custom_x is not None and custom_y is not None
                else Coordinate(zone.location.x, zone.location.y)
            )
            pkg = SupplyPackage(
                supply_type=SupplyType(supply_type) if isinstance(supply_type, str) else supply_type,
                weight_kg=weight_kg,
                quantity=quantity,
                description=notes,
            )
            req_id = self._next_id("REQ", "request", width=3)
            req = DeliveryRequest(
                request_id=req_id,
                zone_id=zone.zone_id,
                destination=dest,
                package=pkg,
                priority=PriorityLevel(priority) if isinstance(priority, str) else priority,
                status=MissionStatus.PENDING,
                created_tick=self.tick,
                notes=notes,
            )
            self.requests[req.request_id] = req
            self._log(
                "REQUEST_CREATED",
                f"New {req.priority.value} request {req.request_id}: "
                f"{pkg.weight_kg:.1f} kg {pkg.supply_type.value} to {zone.name}.",
                entity_id=req.request_id,
                severity="INFO",
            )
            self._persist()
            return req

    def update_request_priority(
        self, request_id: str, priority: PriorityLevel | str
    ) -> DeliveryRequest:
        with self._lock:
            req = self._get_request_or_404(request_id)
            old = req.priority
            new_prio = PriorityLevel(priority) if isinstance(priority, str) else priority
            req.update_priority(new_prio)
            self._log(
                "REQUEST_REPRIORITIZED",
                f"Request {req.request_id} priority updated from {old.value} to {new_prio.value}.",
                entity_id=req.request_id,
                severity="INFO",
            )
            self._persist()
            return req

    def cancel_request(self, request_id: str) -> DeliveryRequest:
        with self._lock:
            req = self._get_request_or_404(request_id)
            req.cancel()
            if req.mission_id and req.mission_id in self.missions:
                mission = self.missions[req.mission_id]
                if mission.status in (MissionStatus.ASSIGNED, MissionStatus.IN_FLIGHT):
                    mission.status = MissionStatus.CANCELLED
                    mission.completed_tick = self.tick
                    mission.leg = "RETURNING"
                    drone = self.drones.get(mission.drone_id)
                    if drone is not None:
                        drone.unload_payload()
                        home = self.zones.get(drone.home_base_id)
                        if home and drone.position.distance_to(home.location) <= 1e-6:
                            drone.set_status(DroneStatus.AVAILABLE)
                            drone.set_active_mission(None)
                        else:
                            drone.set_status(DroneStatus.RETURNING)
            self._log(
                "REQUEST_CANCELLED",
                f"Request {req.request_id} cancelled."
                + (
                    f" Drone {req.assigned_drone_id} recalled to base."
                    if req.assigned_drone_id
                    else ""
                ),
                entity_id=req.request_id,
                severity="WARNING",
            )
            self._persist()
            return req

    # --- Zone & hazard management ---

    def update_zone(
        self,
        zone_id: str,
        weather: Optional[WeatherCondition | str] = None,
        active: Optional[bool] = None,
    ) -> Zone:
        with self._lock:
            zone = self._get_zone_or_404(zone_id)
            changes: list[str] = []
            if weather is not None:
                new_weather = WeatherCondition(weather) if isinstance(weather, str) else weather
                zone.weather = new_weather
                changes.append(f"weather={new_weather.value}")
            if active is not None:
                zone.active = bool(active)
                changes.append(f"active={zone.active}")
            if changes:
                self._log(
                    "ZONE_UPDATED",
                    f"Zone {zone.name} ({zone.zone_id}) updated: {', '.join(changes)}.",
                    entity_id=zone.zone_id,
                    severity="WARNING" if zone.zone_type == ZoneType.NO_FLY else "INFO",
                )
                self._persist()
            return zone

    # --- Constraint evaluation & Dispatch ---

    def check_no_fly_zones(self, origin: Coordinate, destination: Coordinate) -> None:
        """Raise NoFlyZoneViolationError if direct route intersects any active NO_FLY zone."""
        for zone in self.zones.values():
            if zone.zone_type == ZoneType.NO_FLY and zone.active:
                if zone.segment_intersects(origin, destination):
                    raise NoFlyZoneViolationError(
                        f"Flight path intersects active no-fly zone '{zone.name}' ({zone.zone_id})."
                    )

    def evaluate_drone_for_request(
        self, drone: Drone, request: DeliveryRequest
    ) -> CandidateAssignment:
        """Validate a single drone against all constraints for a request."""
        zone = self.zones.get(request.zone_id)
        weather = zone.weather if zone is not None else WeatherCondition.CLEAR
        distance_km = round(drone.position.distance_to(request.destination), 2)

        # Check airspace hazards first, then drone-specific constraints
        if drone.status != DroneStatus.AVAILABLE:
            raise DroneUnavailableError(
                f"Drone {drone.drone_id} ({drone.name}) is {drone.status.value} and unavailable."
            )
        self.check_no_fly_zones(drone.position, request.destination)
        est_battery = drone.validate_mission(
            distance_km=distance_km,
            payload_kg=request.package.weight_kg,
            weather=weather,
        )
        eta_ticks = drone.estimate_outbound_eta_ticks(
            distance_km=distance_km,
            payload_kg=request.package.weight_kg,
            weather=weather,
        )
        return CandidateAssignment(
            drone=drone,
            request=request,
            distance_km=distance_km,
            estimated_battery_pct=est_battery,
            eta_ticks=eta_ticks,
        )

    def _execute_assignment(
        self, candidate: CandidateAssignment, strategy_used: str
    ) -> DispatchMission:
        drone = candidate.drone
        req = candidate.request
        mission_id = self._next_id("MSN", "mission", width=3)

        mission = DispatchMission(
            mission_id=mission_id,
            request_id=req.request_id,
            drone_id=drone.drone_id,
            origin_base_id=drone.home_base_id,
            origin=Coordinate(drone.position.x, drone.position.y),
            destination=Coordinate(req.destination.x, req.destination.y),
            distance_km=candidate.distance_km,
            estimated_battery_pct=candidate.estimated_battery_pct,
            strategy_used=strategy_used,
            status=MissionStatus.IN_FLIGHT,
            started_tick=self.tick,
            eta_ticks=candidate.eta_ticks,
            leg="OUTBOUND",
        )
        self.missions[mission_id] = mission
        drone.load_payload(req.package.weight_kg)
        drone.set_status(DroneStatus.EN_ROUTE)
        drone.set_active_mission(mission_id)
        req.assign(drone.drone_id, mission_id)

        dest_zone = self.zones.get(req.zone_id)
        zone_label = dest_zone.name if dest_zone else req.zone_id
        self._log(
            "MISSION_DISPATCHED",
            f"Dispatched {drone.name} ({drone.drone_id}) on {mission_id} for {req.request_id} "
            f"({req.package.weight_kg:.1f} kg -> {zone_label}, {candidate.distance_km:.1f} km, "
            f"ETA {candidate.eta_ticks}t, est {candidate.estimated_battery_pct:.1f}% bat) via {strategy_used}.",
            entity_id=mission_id,
            severity="SUCCESS",
        )
        return mission

    def manual_assign(self, request_id: str, drone_id: str) -> DispatchMission:
        with self._lock:
            req = self._get_request_or_404(request_id)
            if req.status != MissionStatus.PENDING:
                raise InvalidOperationError(
                    f"Request {req.request_id} is {req.status.value} and cannot be assigned."
                )
            drone = self._get_drone_or_404(drone_id)
            candidate = self.evaluate_drone_for_request(drone, req)
            mission = self._execute_assignment(candidate, strategy_used="manual_override")
            self._persist()
            return mission

    def dispatch_request(
        self, request_id: str, strategy_key: Optional[str] = None
    ) -> DispatchMission:
        with self._lock:
            req = self._get_request_or_404(request_id)
            if req.status != MissionStatus.PENDING:
                raise InvalidOperationError(
                    f"Request {req.request_id} is {req.status.value} and cannot be dispatched."
                )
            strategy = get_strategy(strategy_key or self.active_strategy_key)
            candidates: list[CandidateAssignment] = []
            reasons: list[str] = []

            for drone in self.drones.values():
                try:
                    candidates.append(self.evaluate_drone_for_request(drone, req))
                except DispatchError as exc:
                    reasons.append(f"{drone.name}: {exc.detail}")

            if not candidates:
                summary = "; ".join(reasons[:4])
                if len(reasons) > 4:
                    summary += f"; +{len(reasons) - 4} more"
                raise NoEligibleDroneError(
                    f"No eligible drone for {req.request_id} ({req.package.weight_kg:.1f} kg). {summary}"
                )

            selected = strategy.select_drone(req, candidates)
            mission = self._execute_assignment(selected, strategy_used=strategy.key)
            self._persist()
            return mission

    def auto_dispatch_all(self, strategy_key: Optional[str] = None) -> dict[str, Any]:
        with self._lock:
            key = strategy_key or self.active_strategy_key
            strategy = get_strategy(key)
            if strategy_key is not None:
                self.active_strategy_key = strategy.key

            pending = [r for r in self.requests.values() if r.status == MissionStatus.PENDING]
            ordered = strategy.prioritize_requests(pending, self.tick)

            dispatched: list[dict[str, Any]] = []
            unassigned: list[dict[str, Any]] = []

            for req in ordered:
                candidates: list[CandidateAssignment] = []
                reasons: list[str] = []
                for drone in self.drones.values():
                    try:
                        candidates.append(self.evaluate_drone_for_request(drone, req))
                    except DispatchError as exc:
                        reasons.append(f"{drone.name}: {exc.code}")
                if not candidates:
                    reason_text = (
                        ", ".join(reasons[:3])
                        + (f" (+{len(reasons) - 3} more)" if len(reasons) > 3 else "")
                        if reasons
                        else "No drones registered"
                    )
                    unassigned.append({"request_id": req.request_id, "reason": reason_text})
                    self._log(
                        "DISPATCH_SKIPPED",
                        f"Could not assign {req.request_id} ({req.priority.value}, "
                        f"{req.package.weight_kg:.1f} kg): {reason_text}.",
                        entity_id=req.request_id,
                        severity="WARNING",
                    )
                    continue

                selected = strategy.select_drone(req, candidates)
                mission = self._execute_assignment(selected, strategy_used=strategy.key)
                dispatched.append(mission.to_dict())

            self._persist()
            return {
                "strategy": strategy.key,
                "dispatched": dispatched,
                "unassigned": unassigned,
            }

    # --- Simulation loop ---

    def step_simulation(self, steps: int = 1) -> dict[str, Any]:
        with self._lock:
            steps = int(steps)
            if not (1 <= steps <= 50):
                raise InvalidOperationError("Simulation steps must be between 1 and 50.")

            completed_deliveries: list[str] = []
            returned_drones: list[str] = []

            for _ in range(steps):
                self.tick += 1

                for drone in self.drones.values():
                    if drone.status == DroneStatus.CHARGING:
                        full = drone.recharge_step(self.RECHARGE_RATE_PER_TICK)
                        if full:
                            self._log(
                                "DRONE_CHARGED",
                                f"{drone.name} ({drone.drone_id}) finished charging (100%) — AVAILABLE.",
                                entity_id=drone.drone_id,
                                severity="SUCCESS",
                            )
                        continue

                    if drone.status == DroneStatus.EN_ROUTE and drone.active_mission_id:
                        mission = self.missions.get(drone.active_mission_id)
                        if mission is None:
                            drone.set_status(DroneStatus.AVAILABLE)
                            drone.set_active_mission(None)
                            continue
                        req = self.requests.get(mission.request_id)
                        zone = self.zones.get(req.zone_id) if req else None
                        weather = zone.weather if zone else WeatherCondition.CLEAR
                        # Clamp flying weather factor gracefully if weather worsened mid-flight
                        speed = drone.calculate_effective_speed(drone.current_payload_kg, weather)
                        next_pos, moved_km = drone.position.step_towards(mission.destination, speed)
                        drone.set_position(next_pos, moved_km)
                        drain = drone.calculate_battery_drain(
                            moved_km, drone.current_payload_kg, weather
                        )
                        drone.consume_battery(drain)

                        remaining_dist = drone.position.distance_to(mission.destination)
                        if remaining_dist <= 1e-6:
                            drone.unload_payload()
                            if req and req.status != MissionStatus.CANCELLED:
                                req.mark_completed()
                                completed_deliveries.append(req.request_id)
                            mission.leg = "RETURNING"
                            home = self.zones.get(mission.origin_base_id)
                            home_pos = home.location if home else mission.origin
                            mission.eta_ticks = drone.estimate_outbound_eta_ticks(
                                drone.position.distance_to(home_pos), 0.0, weather
                            )
                            drone.set_status(DroneStatus.RETURNING)
                            zone_name = zone.name if zone else (req.zone_id if req else "target")
                            self._log(
                                "DELIVERY_COMPLETED",
                                f"{drone.name} delivered {req.request_id if req else mission.request_id} "
                                f"at {zone_name} (bat {drone.battery_pct:.1f}%). Returning to base.",
                                entity_id=mission.mission_id,
                                severity="SUCCESS",
                            )
                        else:
                            mission.eta_ticks = drone.estimate_outbound_eta_ticks(
                                remaining_dist, drone.current_payload_kg, weather
                            )
                        continue

                    if drone.status == DroneStatus.RETURNING:
                        mission = (
                            self.missions.get(drone.active_mission_id)
                            if drone.active_mission_id
                            else None
                        )
                        home = self.zones.get(drone.home_base_id)
                        home_pos = home.location if home else (mission.origin if mission else drone.position)
                        speed = drone.calculate_effective_speed(0.0, WeatherCondition.CLEAR)
                        next_pos, moved_km = drone.position.step_towards(home_pos, speed)
                        drone.set_position(next_pos, moved_km)
                        drain = drone.calculate_battery_drain(
                            moved_km, 0.0, WeatherCondition.CLEAR
                        )
                        drone.consume_battery(drain)

                        remaining_dist = drone.position.distance_to(home_pos)
                        if remaining_dist <= 1e-6:
                            if mission:
                                if mission.status != MissionStatus.CANCELLED:
                                    mission.status = MissionStatus.COMPLETED
                                    mission.completed_tick = self.tick
                                mission.eta_ticks = 0
                                mission.leg = "COMPLETED"
                            drone.set_active_mission(None)
                            drone.increment_cycles()
                            returned_drones.append(drone.drone_id)
                            if drone.battery_pct < self.AUTO_CHARGE_THRESHOLD_PCT:
                                drone.set_status(DroneStatus.CHARGING)
                                note = "Low battery — auto-charging."
                                sev = "WARNING"
                            else:
                                drone.set_status(DroneStatus.AVAILABLE)
                                note = "Ready for next sortie."
                                sev = "INFO"
                            self._log(
                                "DRONE_RETURNED",
                                f"{drone.name} returned to {home.name if home else drone.home_base_id} "
                                f"({drone.battery_pct:.1f}% bat). {note}",
                                entity_id=drone.drone_id,
                                severity=sev,
                            )
                        elif mission:
                            mission.eta_ticks = drone.estimate_outbound_eta_ticks(
                                remaining_dist, 0.0, WeatherCondition.CLEAR
                            )

            self._persist()
            return {
                "tick": self.tick,
                "steps_run": steps,
                "completed_deliveries": completed_deliveries,
                "returned_drones": returned_drones,
            }

    # --- Queries, KPIs, and reset ---

    def get_kpis(self) -> dict[str, Any]:
        with self._lock:
            drones = list(self.drones.values())
            requests = list(self.requests.values())
            missions = list(self.missions.values())

            total_drones = len(drones)
            available_drones = sum(1 for d in drones if d.status == DroneStatus.AVAILABLE)
            active_drones = sum(
                1 for d in drones if d.status in (DroneStatus.EN_ROUTE, DroneStatus.DELIVERING, DroneStatus.RETURNING)
            )
            charging_drones = sum(1 for d in drones if d.status == DroneStatus.CHARGING)
            maintenance_drones = sum(1 for d in drones if d.status == DroneStatus.MAINTENANCE)
            avg_battery = (
                round(sum(d.battery_pct for d in drones) / total_drones, 1) if total_drones else 0.0
            )

            pending_requests = [r for r in requests if r.status == MissionStatus.PENDING]
            completed_requests = [r for r in requests if r.status == MissionStatus.COMPLETED]
            cancelled_requests = [r for r in requests if r.status == MissionStatus.CANCELLED]
            active_requests = [r for r in requests if r.status == MissionStatus.IN_FLIGHT]
            critical_pending = sum(1 for r in pending_requests if r.priority == PriorityLevel.CRITICAL)

            non_cancelled = len(requests) - len(cancelled_requests)
            fulfillment_rate = (
                round((len(completed_requests) / non_cancelled) * 100.0, 1)
                if non_cancelled > 0
                else 0.0
            )
            delivered_payload_kg = round(
                sum(r.package.weight_kg for r in completed_requests), 1
            )
            active_missions = sum(1 for m in missions if m.status == MissionStatus.IN_FLIGHT)
            total_distance_km = round(sum(d.total_distance_km for d in drones), 1)

            return {
                "tick": self.tick,
                "total_drones": total_drones,
                "available_drones": available_drones,
                "active_drones": active_drones,
                "charging_drones": charging_drones,
                "maintenance_drones": maintenance_drones,
                "avg_battery_pct": avg_battery,
                "total_requests": len(requests),
                "pending_requests": len(pending_requests),
                "critical_pending": critical_pending,
                "in_flight_requests": len(active_requests),
                "completed_requests": len(completed_requests),
                "cancelled_requests": len(cancelled_requests),
                "active_missions": active_missions,
                "fulfillment_rate_pct": fulfillment_rate,
                "delivered_payload_kg": delivered_payload_kg,
                "total_distance_km": total_distance_km,
            }

    def get_logs(self, limit: int = 100) -> list[dict[str, Any]]:
        with self._lock:
            slice_entries = self.audit_logs[-limit:] if limit > 0 else self.audit_logs
            return [entry.to_dict() for entry in reversed(slice_entries)]

    def get_state_snapshot(self) -> dict[str, Any]:
        with self._lock:
            return {
                "tick": self.tick,
                "active_strategy": self.active_strategy_key,
                "strategies": [s.to_metadata() for s in STRATEGY_REGISTRY.values()],
                "zones": [z.to_dict() for z in self.zones.values()],
                "drones": [d.to_dict() for d in self.drones.values()],
                "requests": [r.to_dict() for r in self.requests.values()],
                "missions": [m.to_dict() for m in self.missions.values()],
                "kpis": self.get_kpis(),
                "logs": self.get_logs(limit=120),
            }

    def reset_demo_data(self) -> dict[str, Any]:
        with self._lock:
            seed = build_seed_scenario()
            self.tick = seed["tick"]
            self.active_strategy_key = seed["active_strategy"]
            self._counters = seed["counters"]
            self.zones = seed["zones"]
            self.drones = seed["drones"]
            self.requests = seed["requests"]
            self.missions = seed["missions"]
            self.audit_logs = seed["audit_logs"]
            self._persist()
            return self.get_state_snapshot()
