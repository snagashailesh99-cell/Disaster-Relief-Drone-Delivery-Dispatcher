"""FastAPI REST API tests verifying endpoints, error payloads, and static frontend serving."""

from __future__ import annotations

from fastapi.testclient import TestClient


def test_frontend_index_served_at_root(client: TestClient) -> None:
    res = client.get("/")
    assert res.status_code == 200
    assert "AERO-AID" in res.text


def test_state_and_core_crud_endpoints(client: TestClient) -> None:
    state = client.get("/api/state")
    assert state.status_code == 200
    data = state.json()
    assert len(data["drones"]) == 6
    assert len(data["requests"]) == 7
    assert len(data["zones"]) == 10

    # Register a new drone
    reg = client.post(
        "/api/drones",
        json={
            "name": "Zephyr-9",
            "drone_type": "FIXED_WING",
            "home_base_id": "BASE-ALPHA",
            "battery_pct": 95,
        },
    )
    assert reg.status_code == 201
    drone_id = reg.json()["drone_id"]

    # Toggle maintenance twice
    m1 = client.post(f"/api/drones/{drone_id}/maintenance")
    assert m1.status_code == 200
    assert m1.json()["status"] == "MAINTENANCE"
    m2 = client.post(f"/api/drones/{drone_id}/maintenance")
    assert m2.json()["status"] == "AVAILABLE"

    # Recharge instant
    chg = client.post(f"/api/drones/{drone_id}/recharge", json={"instant": True})
    assert chg.status_code == 200
    assert chg.json()["battery_pct"] == 100.0

    # Create & reprioritize & cancel a request
    req = client.post(
        "/api/requests",
        json={
            "zone_id": "DZ-01",
            "supply_type": "MEDICAL_KIT",
            "weight_kg": 3.5,
            "priority": "MEDIUM",
            "notes": "API smoke test",
        },
    )
    assert req.status_code == 201
    req_id = req.json()["request_id"]

    prio = client.patch(f"/api/requests/{req_id}/priority", json={"priority": "CRITICAL"})
    assert prio.status_code == 200
    assert prio.json()["priority"] == "CRITICAL"

    cancel = client.post(f"/api/requests/{req_id}/cancel")
    assert cancel.status_code == 200
    assert cancel.json()["status"] == "CANCELLED"


def test_dispatch_simulation_kpis_logs_and_reset(client: TestClient) -> None:
    strat = client.put("/api/strategies/urgency_first")
    assert strat.status_code == 200
    assert strat.json()["key"] == "urgency_first"

    auto = client.post("/api/dispatch/auto", json={})
    assert auto.status_code == 200
    assert len(auto.json()["dispatched"]) == 5

    step = client.post("/api/simulation/step", json={"steps": 3})
    assert step.status_code == 200
    assert step.json()["tick"] == 3

    kpis = client.get("/api/kpis")
    assert kpis.status_code == 200
    assert kpis.json()["tick"] == 3

    logs = client.get("/api/logs?limit=20")
    assert logs.status_code == 200
    assert len(logs.json()) > 0

    reset = client.post("/api/reset")
    assert reset.status_code == 200
    assert reset.json()["tick"] == 0
    assert len(reset.json()["missions"]) == 0


def test_structured_domain_error_responses(client: TestClient) -> None:
    # InsufficientPayloadError -> 400
    err_payload = client.post(
        "/api/dispatch/manual",
        json={"request_id": "REQ-103", "drone_id": "DRN-FW1"},
    )
    assert err_payload.status_code == 400
    assert err_payload.json()["error_code"] == "INSUFFICIENT_PAYLOAD"

    # WeatherConstraintError -> 400
    err_weather = client.post(
        "/api/dispatch/manual",
        json={"request_id": "REQ-102", "drone_id": "DRN-MR2"},
    )
    assert err_weather.status_code == 400
    assert err_weather.json()["error_code"] == "WEATHER_CONSTRAINT"

    # Not found -> 404
    err_404 = client.post("/api/requests/REQ-DOES-NOT-EXIST/cancel")
    assert err_404.status_code == 404
    assert err_404.json()["error_code"] == "NOT_FOUND"
