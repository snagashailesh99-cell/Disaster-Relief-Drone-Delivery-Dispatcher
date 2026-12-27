"""Strategy pattern implementations for autonomous drone assignment."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass

from backend.domain.drones import Drone
from backend.domain.exceptions import InvalidOperationError
from backend.domain.models import DeliveryRequest


@dataclass
class CandidateAssignment:
    """Evaluated drone-to-request pairing with calculated flight metrics."""

    drone: Drone
    request: DeliveryRequest
    distance_km: float
    estimated_battery_pct: float
    eta_ticks: int
    score: float = 0.0


class DispatchStrategy(ABC):
    """Abstract base strategy governing request prioritization and drone selection."""

    @property
    @abstractmethod
    def key(self) -> str:
        """Stable machine identifier for API/UI selection."""

    @property
    @abstractmethod
    def name(self) -> str:
        """Human-readable strategy name."""

    @property
    @abstractmethod
    def description(self) -> str:
        """Brief description of how this strategy optimizes assignments."""

    @abstractmethod
    def prioritize_requests(
        self, requests: list[DeliveryRequest], current_tick: int
    ) -> list[DeliveryRequest]:
        """Return pending requests ordered for dispatch processing."""

    @abstractmethod
    def select_drone(
        self, request: DeliveryRequest, candidates: list[CandidateAssignment]
    ) -> CandidateAssignment:
        """Select the best eligible candidate assignment for a request."""

    def to_metadata(self) -> dict[str, str]:
        return {
            "key": self.key,
            "name": self.name,
            "description": self.description,
        }


class UrgencyFirstDispatcher(DispatchStrategy):
    """Strictly serves highest-priority requests first using the fastest ETA drone."""

    @property
    def key(self) -> str:
        return "urgency_first"

    @property
    def name(self) -> str:
        return "Urgency First"

    @property
    def description(self) -> str:
        return "Prioritizes CRITICAL/HIGH requests first and picks the drone with the lowest ETA."

    def prioritize_requests(
        self, requests: list[DeliveryRequest], current_tick: int
    ) -> list[DeliveryRequest]:
        return sorted(
            requests,
            key=lambda req: (-req.priority.weight, req.created_tick, -req.package.weight_kg),
        )

    def select_drone(
        self, request: DeliveryRequest, candidates: list[CandidateAssignment]
    ) -> CandidateAssignment:
        if not candidates:
            raise InvalidOperationError("No candidate assignments provided.")
        best = min(
            candidates,
            key=lambda c: (
                c.eta_ticks,
                c.distance_km,
                -(c.drone.battery_pct - c.estimated_battery_pct),
            ),
        )
        best.score = round(100.0 / (1.0 + best.eta_ticks * 0.25), 2)
        return best


class NearestAvailableDispatcher(DispatchStrategy):
    """Minimizes total flight distance in FIFO order to conserve fleet battery."""

    @property
    def key(self) -> str:
        return "nearest_available"

    @property
    def name(self) -> str:
        return "Nearest Available"

    @property
    def description(self) -> str:
        return "Processes requests oldest-first and assigns the closest capable drone."

    def prioritize_requests(
        self, requests: list[DeliveryRequest], current_tick: int
    ) -> list[DeliveryRequest]:
        return sorted(
            requests,
            key=lambda req: (req.created_tick, -req.priority.weight),
        )

    def select_drone(
        self, request: DeliveryRequest, candidates: list[CandidateAssignment]
    ) -> CandidateAssignment:
        if not candidates:
            raise InvalidOperationError("No candidate assignments provided.")
        best = min(
            candidates,
            key=lambda c: (
                c.distance_km,
                c.estimated_battery_pct,
                -c.drone.battery_pct,
            ),
        )
        best.score = round(max(0.0, 100.0 - best.distance_km), 2)
        return best


class BalancedScoreDispatcher(DispatchStrategy):
    """Optimizes a weighted multi-factor utility score with starvation prevention."""

    @property
    def key(self) -> str:
        return "balanced_score"

    @property
    def name(self) -> str:
        return "Balanced Score"

    @property
    def description(self) -> str:
        return (
            "Balances urgency + wait-time aging with ETA (35%), battery margin (30%), "
            "right-sized payload fit (25%), and proximity (10%)."
        )

    def prioritize_requests(
        self, requests: list[DeliveryRequest], current_tick: int
    ) -> list[DeliveryRequest]:
        return sorted(
            requests,
            key=lambda req: -(
                req.priority.weight * 25 + max(0, current_tick - req.created_tick) * 3
            ),
        )

    def select_drone(
        self, request: DeliveryRequest, candidates: list[CandidateAssignment]
    ) -> CandidateAssignment:
        if not candidates:
            raise InvalidOperationError("No candidate assignments provided.")
        for c in candidates:
            eta_score = 1.0 / (1.0 + c.eta_ticks * 0.25)
            battery_margin_score = max(0.0, (c.drone.battery_pct - c.estimated_battery_pct) / 100.0)
            payload_fit_score = min(1.0, c.request.package.weight_kg / c.drone.max_payload_kg)
            proximity_score = max(0.0, 1.0 - c.distance_km / 100.0)
            weighted = (
                0.35 * eta_score
                + 0.30 * battery_margin_score
                + 0.25 * payload_fit_score
                + 0.10 * proximity_score
            )
            c.score = round(weighted * 100.0, 2)
        return max(candidates, key=lambda c: (c.score, -c.eta_ticks, -c.distance_km))


STRATEGY_REGISTRY: dict[str, DispatchStrategy] = {
    "urgency_first": UrgencyFirstDispatcher(),
    "nearest_available": NearestAvailableDispatcher(),
    "balanced_score": BalancedScoreDispatcher(),
}


def get_strategy(strategy_key: str) -> DispatchStrategy:
    """Resolve a dispatch strategy by key or raise InvalidOperationError."""
    strategy = STRATEGY_REGISTRY.get(strategy_key)
    if strategy is None:
        valid = ", ".join(STRATEGY_REGISTRY.keys())
        raise InvalidOperationError(
            f"Unknown dispatch strategy '{strategy_key}'. Valid options: {valid}."
        )
    return strategy
