"""FastAPI application factory and ASGI entrypoint."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from backend.api.routes import router as api_router
from backend.domain.exceptions import (
    DispatchError,
    DroneUnavailableError,
    NoEligibleDroneError,
)
from backend.persistence.repository import SQLiteRepository
from backend.services.dispatch_engine import DispatchEngine

BASE_DIR = Path(__file__).resolve().parent.parent
DEFAULT_DB_PATH = BASE_DIR / "backend" / "data" / "dispatcher.db"
FRONTEND_DIR = BASE_DIR / "frontend"


def create_app(db_path: Optional[str | Path] = None) -> FastAPI:
    """Create and configure the FastAPI application backed by SQLite persistence."""
    resolved_db = Path(db_path) if db_path is not None else DEFAULT_DB_PATH
    repository = SQLiteRepository(resolved_db)
    engine = DispatchEngine(repository=repository, auto_seed=True)

    app = FastAPI(
        title="Disaster-Relief Drone Delivery Dispatcher",
        description="OOP autonomous drone dispatch & simulation API for disaster response.",
        version="1.0.0",
    )
    app.state.repository = repository
    app.state.engine = engine

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.exception_handler(DispatchError)
    async def dispatch_error_handler(_: Request, exc: DispatchError) -> JSONResponse:
        status_code = (
            409 if isinstance(exc, (DroneUnavailableError, NoEligibleDroneError)) else 400
        )
        return JSONResponse(
            status_code=status_code,
            content={"error_code": exc.code, "detail": exc.detail},
        )

    @app.exception_handler(KeyError)
    async def key_error_handler(_: Request, exc: KeyError) -> JSONResponse:
        detail = exc.args[0] if exc.args else "Resource not found."
        return JSONResponse(
            status_code=404,
            content={"error_code": "NOT_FOUND", "detail": str(detail)},
        )

    # Register REST API routes before mounting the static frontend at root
    app.include_router(api_router)

    if FRONTEND_DIR.is_dir():
        app.mount("/", StaticFiles(directory=str(FRONTEND_DIR), html=True), name="frontend")

    return app


app = create_app(os.getenv("DISPATCHER_DB_PATH"))
