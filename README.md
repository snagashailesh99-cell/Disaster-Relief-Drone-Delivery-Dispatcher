# AERO-AID — Disaster-Relief Drone Delivery Dispatcher

A full-stack autonomous drone dispatch and simulation platform built with a **Python OOP backend (FastAPI + SQLite)** and an **interactive dark-tactical web dashboard**.

The system simulates emergency relief operations in the **Cascadia Bay Earthquake & Flood Relief** sector (100 × 100 km grid), assigning medical kits, clean water, rations, and communications gear to heterogeneous drones while strictly enforcing payload limits, battery reserve margins, weather tolerances, and no-fly hazard corridors.

---

## Project Structure

```text
├── backend/
│   ├── __init__.py
│   ├── main.py                       # FastAPI app factory, exception handlers & static mount
│   ├── api/
│   │   ├── schemas.py                # Pydantic v2 request schemas
│   │   └── routes.py                 # REST API endpoints (/api/*)
│   ├── domain/
│   │   ├── enums.py                  # PriorityLevel, DroneStatus, MissionStatus, etc.
│   │   ├── exceptions.py             # Custom DispatchError hierarchy
│   │   ├── models.py                 # Coordinate, SupplyPackage, Zone, DeliveryRequest, DispatchMission
│   │   └── drones.py                 # Abstract Drone (ABC) + FixedWing, MultiRotor, HeavyLift subclasses
│   ├── strategies/
│   │   └── dispatch_strategy.py      # Strategy Pattern: UrgencyFirst, NearestAvailable, BalancedScore
│   ├── persistence/
│   │   ├── repository.py             # Thread-safe SQLiteRepository (state survives reloads)
│   │   └── seed.py                   # Cascadia Bay seed scenario (bases, drop zones, NFZs, fleet, requests)
│   └── services/
│       └── dispatch_engine.py        # DispatchEngine facade orchestrating constraints & simulation ticks
├── frontend/
│   ├── index.html                    # Operations dashboard layout
│   ├── styles.css                    # Responsive dark tactical theme
│   └── js/
│       ├── api.js                    # Backend REST client
│       ├── map.js                    # High-DPI interactive HTML5 Canvas sector grid
│       └── app.js                    # State sync, dispatch controls, telemetry & audit log
├── tests/
│   ├── conftest.py                   # Isolated SQLite DB & TestClient fixtures
│   ├── test_oop_domain.py            # ABC, polymorphism, encapsulation & geometry tests
│   ├── test_strategies.py            # Dispatch strategy ordering & selection tests
│   ├── test_engine_and_sim.py        # Constraints, sim ticks, cancellation & SQLite reload tests
│   └── test_api.py                   # FastAPI REST endpoint & error payload tests
├── requirements.txt
└── README.md
```

---

## Setup & Run Instructions

### 1. Install Dependencies

Using Python 3.10+ (recommended in a virtual environment or your configured Python interpreter):

```powershell
# Optional: create and activate a virtual environment
python -m venv .venv
.\.venv\Scripts\Activate.ps1

pip install -r requirements.txt
```

### 2. Run the Backend (+ Integrated Frontend Dashboard)

FastAPI serves both the REST API (`/api/*`) and the static web frontend at `/`:

```powershell
uvicorn backend.main:app --reload --host 127.0.0.1 --port 8000
```

- **Dashboard UI:** http://127.0.0.1:8000
- **Interactive Swagger API Docs:** http://127.0.0.1:8000/docs

### 3. (Optional) Run the Frontend Separately

If you prefer serving `frontend/` on its own port (the API client automatically targets `http://127.0.0.1:8000` via CORS):

```powershell
python -m http.server 5500 --directory frontend
```

Open http://127.0.0.1:5500.

### 4. Run Automated Tests

```powershell
pytest -v
```

---

## OOP Architecture Notes

| OOP Principle | Where Applied | How It Works |
| :--- | :--- | :--- |
| **Abstraction (`ABC`)** | `backend/domain/drones.py`, `backend/strategies/dispatch_strategy.py` | `Drone` and `DispatchStrategy` define abstract contracts (`@abstractmethod`) that cannot be instantiated directly. |
| **Inheritance** | `FixedWingDrone`, `MultiRotorDrone`, `HeavyLiftDrone` | Concrete airframe classes inherit shared lifecycle, safety reserve, and template validation (`validate_mission`) from `Drone`. |
| **Polymorphism** | `calculate_battery_drain`, `calculate_effective_speed`, `weather_tolerance`, `max_payload_kg`, `max_range_km` | `DispatchEngine` treats every drone uniformly via the `Drone` interface while each subclass computes its own aerodynamics, drain, speed, and storm capability. |
| **Encapsulation & Validation** | `Drone` (`_battery_pct`, `_status`, `_current_payload_kg`, `_position`), `Coordinate`, `SupplyPackage`, `DeliveryRequest` | Mutable state is stored privately behind `@property` getters and validated mutator methods (`load_payload`, `consume_battery`, `recharge_step`, `assign`, `cancel`) preventing invalid states. |
| **Strategy Pattern** | `UrgencyFirstDispatcher`, `NearestAvailableDispatcher`, `BalancedScoreDispatcher` | `DispatchEngine` delegates request ordering and drone selection to whichever `DispatchStrategy` is active, enabling hot-swapping from the UI/API without conditional branching. |
| **Custom Exceptions** | `backend/domain/exceptions.py` | `InsufficientPayloadError`, `BatteryRangeExceededError`, `WeatherConstraintError`, `NoFlyZoneViolationError`, `DroneUnavailableError`, and `NoEligibleDroneError` map cleanly to HTTP `400`/`409` JSON errors with `error_code` and `detail`. |
| **Composition & Persistence** | `DispatchEngine` + `SQLiteRepository` | `DispatchEngine` composes domain models, strategies, and a thread-safe SQLite repository so ticks, drone telemetry, requests, missions, and audit logs survive server reloads. |

---

## Key REST Endpoints

- `GET /api/state` — Full snapshot (tick, strategy, zones, drones, requests, missions, KPIs, logs)
- `GET /api/drones`, `POST /api/drones`, `POST /api/drones/{id}/recharge`, `POST /api/drones/{id}/maintenance`
- `GET /api/requests`, `POST /api/requests`, `PATCH /api/requests/{id}/priority`, `POST /api/requests/{id}/cancel`
- `GET /api/zones`, `PATCH /api/zones/{id}` (update weather or toggle No-Fly zones)
- `GET /api/strategies`, `PUT /api/strategies/{key}`
- `POST /api/dispatch/auto`, `POST /api/dispatch/manual`
- `POST /api/simulation/step`
- `GET /api/kpis`, `GET /api/logs`, `POST /api/reset`
