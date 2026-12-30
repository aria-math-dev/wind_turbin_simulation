"""SQLite-backed simulation history persistence with filtering, pagination, and full-record retrieval."""

from __future__ import annotations

import json
import os
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path
from threading import Lock

_DEFAULT_DB = Path(__file__).resolve().parent / "data" / "simulations.db"


class SimulationStore:
    def __init__(self, db_path: str | Path | None = None):
        env_path = os.environ.get("MDP_DB_PATH")
        self._path = str(db_path if db_path is not None else (env_path or _DEFAULT_DB))
        self._lock = Lock()
        if self._path != ":memory:":
            Path(self._path).parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(self._path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._init_schema()

    def _init_schema(self) -> None:
        with self._lock:
            self._conn.execute(
                """
                CREATE TABLE IF NOT EXISTS simulations (
                    simulation_id TEXT PRIMARY KEY,
                    created_at TEXT NOT NULL,
                    label TEXT,
                    terrain TEXT NOT NULL,
                    wind_speed_m_s REAL NOT NULL,
                    wind_angle_deg REAL NOT NULL,
                    surge_depth_m REAL NOT NULL,
                    resilience_score REAL NOT NULL,
                    risk_rating TEXT NOT NULL,
                    breached INTEGER NOT NULL,
                    peak_suction_kpa REAL NOT NULL,
                    wind_base_shear_kn REAL NOT NULL,
                    surge_base_shear_kn REAL NOT NULL,
                    combined_moment_kn_m REAL NOT NULL,
                    request_json TEXT NOT NULL,
                    result_json TEXT NOT NULL
                )
                """
            )
            self._conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_sim_created_at ON simulations (created_at DESC)"
            )
            self._conn.commit()

    def save(self, request_payload: dict, result_payload: dict, label: str | None = None) -> dict:
        sim_id = str(uuid.uuid4())
        created_at = datetime.now(timezone.utc).isoformat()
        wind = result_payload["wind"]
        surge = result_payload["surge"]
        risk = result_payload["risk"]
        summary = risk["structural_summary"]

        req_wind = request_payload.get("wind", {})
        req_surge = request_payload.get("surge", {})

        # Omit bulky velocity vector list from DB snapshot if oversized? Keep full fidelity for reports/replays.
        record_meta = {
            "simulation_id": sim_id,
            "created_at": created_at,
            "label": label,
            "terrain": str(req_wind.get("terrain", "coastal")),
            "wind_speed_m_s": float(req_wind.get("speed_m_s", 44.0)),
            "wind_angle_deg": float(wind.get("angle_deg", 0.0)),
            "surge_depth_m": float(req_surge.get("depth_m", 0.0)),
            "resilience_score": float(risk["resilience_score"]),
            "risk_rating": str(risk.get("risk_rating", "unknown")),
            "breached": bool(wind["breached"]),
            "peak_suction_kpa": float(wind.get("peak_suction_kpa", 0.0)),
            "wind_base_shear_kn": float(summary["wind_base_shear_kn"]),
            "surge_base_shear_kn": float(summary["surge_base_shear_kn"]),
            "combined_moment_kn_m": float(summary["combined_overturning_moment_kn_m"]),
        }
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO simulations (
                    simulation_id, created_at, label, terrain, wind_speed_m_s, wind_angle_deg,
                    surge_depth_m, resilience_score, risk_rating, breached, peak_suction_kpa,
                    wind_base_shear_kn, surge_base_shear_kn, combined_moment_kn_m,
                    request_json, result_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    sim_id,
                    created_at,
                    label,
                    record_meta["terrain"],
                    record_meta["wind_speed_m_s"],
                    record_meta["wind_angle_deg"],
                    record_meta["surge_depth_m"],
                    record_meta["resilience_score"],
                    record_meta["risk_rating"],
                    1 if record_meta["breached"] else 0,
                    record_meta["peak_suction_kpa"],
                    record_meta["wind_base_shear_kn"],
                    record_meta["surge_base_shear_kn"],
                    record_meta["combined_moment_kn_m"],
                    json.dumps(request_payload),
                    json.dumps(result_payload),
                ),
            )
            self._conn.commit()
        return record_meta

    def list(
        self,
        *,
        terrain: str | None = None,
        breached: bool | None = None,
        min_score: float | None = None,
        max_score: float | None = None,
        label: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> dict:
        clauses = []
        params: list = []
        if terrain is not None:
            clauses.append("terrain = ?")
            params.append(terrain)
        if breached is not None:
            clauses.append("breached = ?")
            params.append(1 if breached else 0)
        if min_score is not None:
            clauses.append("resilience_score >= ?")
            params.append(float(min_score))
        if max_score is not None:
            clauses.append("resilience_score <= ?")
            params.append(float(max_score))
        if label is not None:
            clauses.append("label LIKE ?")
            params.append(f"%{label}%")

        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        with self._lock:
            total = int(
                self._conn.execute(f"SELECT COUNT(*) FROM simulations {where}", params).fetchone()[0]
            )
            rows = self._conn.execute(
                f"""
                SELECT simulation_id, created_at, label, terrain, wind_speed_m_s, wind_angle_deg,
                       surge_depth_m, resilience_score, risk_rating, breached, peak_suction_kpa,
                       wind_base_shear_kn, surge_base_shear_kn, combined_moment_kn_m
                FROM simulations
                {where}
                ORDER BY created_at DESC
                LIMIT ? OFFSET ?
                """,
                [*params, int(limit), int(offset)],
            ).fetchall()

        items = []
        for r in rows:
            item = dict(r)
            item["breached"] = bool(item["breached"])
            items.append(item)
        return {"total": total, "limit": int(limit), "offset": int(offset), "items": items}

    def get(self, simulation_id: str) -> dict | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM simulations WHERE simulation_id = ?",
                (simulation_id,),
            ).fetchone()
        if row is None:
            return None
        return {
            "simulation_id": row["simulation_id"],
            "created_at": row["created_at"],
            "label": row["label"],
            "summary": {
                "terrain": row["terrain"],
                "wind_speed_m_s": row["wind_speed_m_s"],
                "wind_angle_deg": row["wind_angle_deg"],
                "surge_depth_m": row["surge_depth_m"],
                "resilience_score": row["resilience_score"],
                "risk_rating": row["risk_rating"],
                "breached": bool(row["breached"]),
                "peak_suction_kpa": row["peak_suction_kpa"],
                "wind_base_shear_kn": row["wind_base_shear_kn"],
                "surge_base_shear_kn": row["surge_base_shear_kn"],
                "combined_moment_kn_m": row["combined_moment_kn_m"],
            },
            "request": json.loads(row["request_json"]),
            "result": json.loads(row["result_json"]),
        }

    def delete(self, simulation_id: str) -> bool:
        with self._lock:
            cur = self._conn.execute(
                "DELETE FROM simulations WHERE simulation_id = ?",
                (simulation_id,),
            )
            self._conn.commit()
            return cur.rowcount > 0

    def clear(self) -> None:
        with self._lock:
            self._conn.execute("DELETE FROM simulations")
            self._conn.commit()


SIMULATION_STORE = SimulationStore()
