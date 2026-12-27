"""Thread-safe SQLite repository persisting full dispatch state across reloads."""

from __future__ import annotations

import json
import sqlite3
import threading
from pathlib import Path
from typing import Any

from backend.domain.drones import Drone
from backend.domain.models import (
    AuditLogEntry,
    DeliveryRequest,
    DispatchMission,
    Zone,
)


class SQLiteRepository:
    """Persists drones, zones, requests, missions, simulation metadata, and logs."""

    def __init__(self, db_path: Path | str) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._init_schema()

    def _init_schema(self) -> None:
        with self._lock:
            cur = self._conn.cursor()
            cur.executescript(
                """
                CREATE TABLE IF NOT EXISTS meta (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS zones (
                    zone_id TEXT PRIMARY KEY,
                    data TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS drones (
                    drone_id TEXT PRIMARY KEY,
                    data TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS requests (
                    request_id TEXT PRIMARY KEY,
                    data TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS missions (
                    mission_id TEXT PRIMARY KEY,
                    data TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS audit_logs (
                    seq INTEGER PRIMARY KEY AUTOINCREMENT,
                    log_id TEXT UNIQUE NOT NULL,
                    data TEXT NOT NULL
                );
                """
            )
            self._conn.commit()

    def is_empty(self) -> bool:
        with self._lock:
            row = self._conn.execute("SELECT COUNT(*) AS cnt FROM drones").fetchone()
            zones_row = self._conn.execute("SELECT COUNT(*) AS cnt FROM zones").fetchone()
            return (row["cnt"] == 0) and (zones_row["cnt"] == 0)

    def save_state(
        self,
        tick: int,
        active_strategy: str,
        counters: dict[str, int],
        zones: dict[str, Zone],
        drones: dict[str, Drone],
        requests: dict[str, DeliveryRequest],
        missions: dict[str, DispatchMission],
        audit_logs: list[AuditLogEntry],
    ) -> None:
        """Atomically persist the entire domain state snapshot inside one transaction."""
        with self._lock:
            cur = self._conn.cursor()
            try:
                cur.execute("BEGIN")
                cur.execute(
                    "INSERT OR REPLACE INTO meta (key, value) VALUES (?, ?)",
                    ("tick", str(tick)),
                )
                cur.execute(
                    "INSERT OR REPLACE INTO meta (key, value) VALUES (?, ?)",
                    ("active_strategy", active_strategy),
                )
                cur.execute(
                    "INSERT OR REPLACE INTO meta (key, value) VALUES (?, ?)",
                    ("next_ids", json.dumps(counters)),
                )

                cur.execute("DELETE FROM zones")
                cur.executemany(
                    "INSERT INTO zones (zone_id, data) VALUES (?, ?)",
                    [(z.zone_id, json.dumps(z.to_dict())) for z in zones.values()],
                )

                cur.execute("DELETE FROM drones")
                cur.executemany(
                    "INSERT INTO drones (drone_id, data) VALUES (?, ?)",
                    [(d.drone_id, json.dumps(d.to_dict())) for d in drones.values()],
                )

                cur.execute("DELETE FROM requests")
                cur.executemany(
                    "INSERT INTO requests (request_id, data) VALUES (?, ?)",
                    [(r.request_id, json.dumps(r.to_dict())) for r in requests.values()],
                )

                cur.execute("DELETE FROM missions")
                cur.executemany(
                    "INSERT INTO missions (mission_id, data) VALUES (?, ?)",
                    [(m.mission_id, json.dumps(m.to_dict())) for m in missions.values()],
                )

                cur.execute("DELETE FROM audit_logs")
                cur.executemany(
                    "INSERT INTO audit_logs (log_id, data) VALUES (?, ?)",
                    [(entry.log_id, json.dumps(entry.to_dict())) for entry in audit_logs],
                )
                self._conn.commit()
            except Exception:
                self._conn.rollback()
                raise

    def load_state(self) -> dict[str, Any]:
        """Load and reconstruct domain objects from SQLite."""
        with self._lock:
            meta_rows = self._conn.execute("SELECT key, value FROM meta").fetchall()
            meta = {row["key"]: row["value"] for row in meta_rows}

            zones = {
                row["zone_id"]: Zone.from_dict(json.loads(row["data"]))
                for row in self._conn.execute("SELECT zone_id, data FROM zones").fetchall()
            }
            drones = {
                row["drone_id"]: Drone.from_dict(json.loads(row["data"]))
                for row in self._conn.execute("SELECT drone_id, data FROM drones").fetchall()
            }
            requests = {
                row["request_id"]: DeliveryRequest.from_dict(json.loads(row["data"]))
                for row in self._conn.execute("SELECT request_id, data FROM requests").fetchall()
            }
            missions = {
                row["mission_id"]: DispatchMission.from_dict(json.loads(row["data"]))
                for row in self._conn.execute("SELECT mission_id, data FROM missions").fetchall()
            }
            audit_logs = [
                AuditLogEntry.from_dict(json.loads(row["data"]))
                for row in self._conn.execute(
                    "SELECT data FROM audit_logs ORDER BY seq ASC"
                ).fetchall()
            ]
            counters = json.loads(meta.get("next_ids", "{}"))
            return {
                "tick": int(meta.get("tick", "0")),
                "active_strategy": meta.get("active_strategy", "balanced_score"),
                "counters": counters,
                "zones": zones,
                "drones": drones,
                "requests": requests,
                "missions": missions,
                "audit_logs": audit_logs,
            }

    def clear_all(self) -> None:
        with self._lock:
            self._conn.executescript(
                """
                DELETE FROM meta;
                DELETE FROM zones;
                DELETE FROM drones;
                DELETE FROM requests;
                DELETE FROM missions;
                DELETE FROM audit_logs;
                """
            )
            self._conn.commit()

    def close(self) -> None:
        with self._lock:
            self._conn.close()
