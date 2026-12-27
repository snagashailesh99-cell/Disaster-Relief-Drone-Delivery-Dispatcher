"""Pydantic v2 schemas validating REST API request payloads."""

from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, Field

from backend.domain.enums import (
    DroneType,
    PriorityLevel,
    SupplyType,
    WeatherCondition,
)


class DroneCreateSchema(BaseModel):
    name: str = Field(..., min_length=2, max_length=40, description="Callsign of the drone")
    drone_type: DroneType
    home_base_id: str = Field(..., min_length=1)
    battery_pct: float = Field(default=100.0, ge=0.0, le=100.0)
    max_payload_kg: Optional[float] = Field(default=None, gt=0.0, le=100.0)
    max_range_km: Optional[float] = Field(default=None, gt=0.0, le=500.0)
    cruise_speed_km_per_tick: Optional[float] = Field(default=None, gt=0.0, le=50.0)


class RechargeSchema(BaseModel):
    instant: bool = False


class RequestCreateSchema(BaseModel):
    zone_id: str = Field(..., min_length=1)
    supply_type: SupplyType
    weight_kg: float = Field(..., gt=0.0, le=50.0)
    priority: PriorityLevel = PriorityLevel.HIGH
    quantity: int = Field(default=1, ge=1, le=500)
    notes: str = Field(default="", max_length=200)
    custom_x: Optional[float] = Field(default=None, ge=0.0, le=100.0)
    custom_y: Optional[float] = Field(default=None, ge=0.0, le=100.0)


class PriorityUpdateSchema(BaseModel):
    priority: PriorityLevel


class ZoneUpdateSchema(BaseModel):
    weather: Optional[WeatherCondition] = None
    active: Optional[bool] = None


class AutoDispatchSchema(BaseModel):
    strategy: Optional[str] = None


class ManualAssignSchema(BaseModel):
    request_id: str = Field(..., min_length=1)
    drone_id: str = Field(..., min_length=1)


class SimStepSchema(BaseModel):
    steps: int = Field(default=1, ge=1, le=50)
