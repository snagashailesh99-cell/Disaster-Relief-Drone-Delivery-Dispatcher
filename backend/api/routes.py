"""FastAPI router exposing all drone dispatch and simulation endpoints."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Query, Request

from backend.api.schemas import (
    AutoDispatchSchema,
    DroneCreateSchema,
    ManualAssignSchema,
    PriorityUpdateSchema,
    RechargeSchema,
    RequestCreateSchema,
    SimStepSchema,
    ZoneUpdateSchema,
)
from backend.services.dispatch_engine import DispatchEngine
from backend.strategies.dispatch_strategy import STRATEGY_REGISTRY

router = APIRouter(prefix="/api", tags=["Dispatch Operations"])


def _engine(request: Request) -> DispatchEngine:
    return request.app.state.engine


@router.get("/state")
def get_state(request: Request) -> dict[str, Any]:
    return _engine(request).get_state_snapshot()


@router.get("/drones")
def list_drones(request: Request) -> list[dict[str, Any]]:
    return [d.to_dict() for d in _engine(request).drones.values()]


@router.post("/drones", status_code=201)
def register_drone(payload: DroneCreateSchema, request: Request) -> dict[str, Any]:
    drone = _engine(request).register_drone(
        name=payload.name,
        drone_type=payload.drone_type,
        home_base_id=payload.home_base_id,
        battery_pct=payload.battery_pct,
        max_payload_kg=payload.max_payload_kg,
        max_range_km=payload.max_range_km,
        cruise_speed_km_per_tick=payload.cruise_speed_km_per_tick,
    )
    return drone.to_dict()


@router.post("/drones/{drone_id}/recharge")
def recharge_drone(
    drone_id: str,
    request: Request,
    payload: RechargeSchema | None = None,
) -> dict[str, Any]:
    instant = payload.instant if payload is not None else False
    drone = _engine(request).recharge_drone(drone_id=drone_id, instant=instant)
    return drone.to_dict()


@router.post("/drones/{drone_id}/maintenance")
def toggle_maintenance(drone_id: str, request: Request) -> dict[str, Any]:
    drone = _engine(request).toggle_maintenance(drone_id=drone_id)
    return drone.to_dict()


@router.get("/requests")
def list_requests(request: Request) -> list[dict[str, Any]]:
    return [r.to_dict() for r in _engine(request).requests.values()]


@router.post("/requests", status_code=201)
def create_request(payload: RequestCreateSchema, request: Request) -> dict[str, Any]:
    req = _engine(request).create_request(
        zone_id=payload.zone_id,
        supply_type=payload.supply_type,
        weight_kg=payload.weight_kg,
        priority=payload.priority,
        quantity=payload.quantity,
        notes=payload.notes,
        custom_x=payload.custom_x,
        custom_y=payload.custom_y,
    )
    return req.to_dict()


@router.patch("/requests/{request_id}/priority")
def update_request_priority(
    request_id: str, payload: PriorityUpdateSchema, request: Request
) -> dict[str, Any]:
    req = _engine(request).update_request_priority(
        request_id=request_id, priority=payload.priority
    )
    return req.to_dict()


@router.post("/requests/{request_id}/cancel")
def cancel_request(request_id: str, request: Request) -> dict[str, Any]:
    req = _engine(request).cancel_request(request_id=request_id)
    return req.to_dict()


@router.get("/zones")
def list_zones(request: Request) -> list[dict[str, Any]]:
    return [z.to_dict() for z in _engine(request).zones.values()]


@router.patch("/zones/{zone_id}")
def update_zone(zone_id: str, payload: ZoneUpdateSchema, request: Request) -> dict[str, Any]:
    zone = _engine(request).update_zone(
        zone_id=zone_id, weather=payload.weather, active=payload.active
    )
    return zone.to_dict()


@router.get("/strategies")
def list_strategies(request: Request) -> dict[str, Any]:
    eng = _engine(request)
    return {
        "active": eng.active_strategy_key,
        "available": [s.to_metadata() for s in STRATEGY_REGISTRY.values()],
    }


@router.put("/strategies/{strategy_key}")
def set_strategy(strategy_key: str, request: Request) -> dict[str, str]:
    return _engine(request).set_strategy(strategy_key)


@router.post("/dispatch/auto")
def auto_dispatch(
    request: Request,
    payload: AutoDispatchSchema | None = None,
) -> dict[str, Any]:
    strategy = payload.strategy if payload is not None else None
    return _engine(request).auto_dispatch_all(strategy_key=strategy)


@router.post("/dispatch/manual")
def manual_assign(payload: ManualAssignSchema, request: Request) -> dict[str, Any]:
    mission = _engine(request).manual_assign(
        request_id=payload.request_id,
        drone_id=payload.drone_id,
    )
    return mission.to_dict()


@router.post("/simulation/step")
def step_simulation(
    request: Request,
    payload: SimStepSchema | None = None,
) -> dict[str, Any]:
    steps = payload.steps if payload is not None else 1
    return _engine(request).step_simulation(steps=steps)


@router.get("/kpis")
def get_kpis(request: Request) -> dict[str, Any]:
    return _engine(request).get_kpis()


@router.get("/logs")
def get_logs(
    request: Request,
    limit: int = Query(default=100, ge=1, le=250),
) -> list[dict[str, Any]]:
    return _engine(request).get_logs(limit=limit)


@router.post("/reset")
def reset_scenario(request: Request) -> dict[str, Any]:
    return _engine(request).reset_demo_data()
