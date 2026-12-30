"""SQLite persistence layer for simulation history, saved scenarios, custom materials, and reports."""

from __future__ import annotations

import json
import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4

from .materials_db import load_custom_material_record

DEFAULT_DB_PATH = Path(__file__).resolve().parent / "data" / "simulator.db"

BUILTIN_SCENARIOS: list[dict[str, Any]] = [
    {
        "id": "scenario-mumbai-cyclone-baseline",
        "name": "Mumbai Konkan Cyclone Baseline (44 m/s)",
        "description": "IS 875 Mumbai coastal baseline with annealed glazing, corrugated metal roof, and 2 m surge.",
        "category": "coastal_cyclone",
        "request": {
            "building": {
                "width": 20.0, "depth": 16.0, "height": 12.0,
                "corner_chamfer": 0.0, "taper_ratio": 0.0, "roof_pitch": 0.0, "stilt_height": 0.0,
            },
            "wind": {"speed_m_s": 44.0, "terrain": "coastal", "direction_deg": 0.0},
            "surge": {"depth_m": 2.0, "froude": 0.7, "shear_capacity_kn": 600.0, "direction_deg": 0.0},
            "materials": {
                "glass": "annealed_6mm",
                "roof": "corrugated_metal_standard_screws",
                "structure": "rcc_m25_frame",
            },
        },
        "is_builtin": True,
    },
    {
        "id": "scenario-gujarat-super-cyclone-mitigated",
        "name": "Gujarat Super Cyclone Aerodynamic Mitigated (50 m/s)",
        "description": "IS 875 50 m/s zone with 10% chamfer, 25% taper, 30 deg gable roof, circular stilts, and cyclone glazing.",
        "category": "mitigated_design",
        "request": {
            "building": {
                "width": 20.0, "depth": 16.0, "height": 12.0,
                "corner_chamfer": 2.0, "taper_ratio": 0.25, "roof_pitch": 30.0, "stilt_height": 3.5,
            },
            "wind": {"speed_m_s": 50.0, "terrain": "coastal", "direction_deg": 45.0},
            "surge": {
                "depth_m": 3.0, "froude": 0.85, "shear_capacity_kn": 600.0,
                "direction_deg": 45.0, "stilt_shape": "circular",
            },
            "materials": {
                "glass": "cyclone_laminated_igu_12mm_plus",
                "roof": "standing_seam_cyclone_clips",
                "structure": "rcc_m40_coastal_grade",
            },
        },
        "is_builtin": True,
    },
    {
        "id": "scenario-extreme-storm-surge",
        "name": "Extreme Coastal Storm Surge (4 m depth)",
        "description": "High-inundation coastal surge scenario evaluating hydrostatic, hydrodynamic, and breaking-wave overturning.",
        "category": "storm_surge",
        "request": {
            "building": {
                "width": 24.0, "depth": 18.0, "height": 14.0,
                "corner_chamfer": 1.5, "taper_ratio": 0.1, "roof_pitch": 15.0, "stilt_height": 4.5,
            },
            "wind": {"speed_m_s": 39.0, "terrain": "coastal", "direction_deg": 20.0},
            "surge": {
                "depth_m": 4.0, "froude": 0.9, "shear_capacity_kn": 800.0,
                "direction_deg": 0.0, "stilt_shape": "circular",
            },
            "materials": {
                "glass": "tempered_curtain_wall_8_10mm",
                "roof": "rcc_slab_cast_in_situ",
                "structure": "rcc_m40_coastal_grade",
            },
        },
        "is_builtin": True,
    },
    {
        "id": "scenario-urban-highrise-oblique",
        "name": "Urban High-Rise Oblique Wind (60 m, 135 deg)",
        "description": "High-rise corner cladding suction and cross-wind overturning study in dense urban terrain.",
        "category": "urban_wind",
        "request": {
            "building": {
                "width": 28.0, "depth": 22.0, "height": 60.0,
                "corner_chamfer": 2.8, "taper_ratio": 0.2, "roof_pitch": 0.0, "stilt_height": 0.0,
            },
            "wind": {"speed_m_s": 44.0, "terrain": "urban", "direction_deg": 135.0},
            "surge": {"depth_m": 0.0, "froude": 0.7},
            "materials": {
                "glass": "cyclone_laminated_igu_12mm_plus",
                "roof": "rcc_slab_cast_in_situ",
                "structure": "rcc_m40_coastal_grade",
            },
        },
        "is_builtin": True,
    },
]


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def get_db_path() -> Path:
    env_path = os.environ.get("SIMULATOR_DB_PATH")
    return Path(env_path) if env_path else DEFAULT_DB_PATH


def _connect() -> sqlite3.Connection:
    path = get_db_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    with _connect() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS simulations (
                id TEXT PRIMARY KEY,
                created_at TEXT NOT NULL,
                name TEXT NOT NULL,
                tags_json TEXT NOT NULL,
                is_baseline INTEGER NOT NULL DEFAULT 0,
                resilience_score REAL NOT NULL,
                request_json TEXT NOT NULL,
                summary_json TEXT NOT NULL,
                result_json TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS scenarios (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                description TEXT NOT NULL DEFAULT '',
                category TEXT NOT NULL DEFAULT 'custom',
                request_json TEXT NOT NULL,
                is_builtin INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS custom_materials (
                category TEXT NOT NULL,
                id TEXT NOT NULL,
                payload_json TEXT NOT NULL,
                created_at TEXT NOT NULL,
                PRIMARY KEY (category, id)
            );

            CREATE TABLE IF NOT EXISTS reports (
                id TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                project_name TEXT NOT NULL DEFAULT 'MDP Coastal Resilience',
                author TEXT NOT NULL DEFAULT 'Lead Computational Engineer',
                status TEXT NOT NULL DEFAULT 'draft',
                tags_json TEXT NOT NULL,
                notes TEXT NOT NULL DEFAULT '',
                source_type TEXT NOT NULL,
                source_run_id TEXT,
                payload_json TEXT NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            """
        )
        now = _utc_now()
        for sc in BUILTIN_SCENARIOS:
            conn.execute(
                """
                INSERT OR IGNORE INTO scenarios
                    (id, name, description, category, request_json, is_builtin, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, 1, ?, ?)
                """,
                (sc["id"], sc["name"], sc["description"], sc["category"], json.dumps(sc["request"]), now, now),
            )
        rows = conn.execute("SELECT payload_json FROM custom_materials").fetchall()
        for row in rows:
            load_custom_material_record(json.loads(row["payload_json"]))


def summarize_result(request_dict: dict[str, Any], result: dict[str, Any]) -> dict[str, Any]:
    surfaces = result["wind"]["surfaces"]
    roof_suctions = [-s["pressure_kpa"] for s in surfaces if s["zone"].startswith("roof") and s["pressure_kpa"] < 0]
    wall_pressures = [abs(s["pressure_kpa"]) for s in surfaces if not s["zone"].startswith("roof")]
    return {
        "resilience_score": result["risk"]["resilience_score"],
        "breached": result["wind"]["breached"],
        "wind_speed_m_s": request_dict.get("wind", {}).get("speed_m_s"),
        "wind_direction_deg": result["wind"].get("direction_deg", 0.0),
        "terrain": request_dict.get("wind", {}).get("terrain"),
        "surge_depth_m": request_dict.get("surge", {}).get("depth_m", 0.0),
        "peak_roof_suction_kpa": round(max(roof_suctions, default=0.0), 3),
        "peak_wall_pressure_kpa": round(max(wall_pressures, default=0.0), 3),
        "wind_overturning_kn_m": result["wind"]["overturning"]["total_overturning_moment_kn_m"],
        "surge_base_shear_kn": round(result["surge"]["base_shear_kn"], 3),
        "surge_overturning_kn_m": result["surge"]["overturning"]["total_overturning_moment_kn_m"],
        "combined_overturning_kn_m": result["risk"]["overturning"]["combined_moment_kn_m"],
        "critical_zone_count": len(result["risk"]["critical_zones"]),
    }


# --- Simulation History ---

def save_simulation(
    request_dict: dict[str, Any],
    result: dict[str, Any],
    name: str | None = None,
    tags: list[str] | None = None,
    is_baseline: bool = False,
) -> dict[str, Any]:
    init_db()
    run_id = f"sim-{uuid4().hex[:12]}"
    created_at = _utc_now()
    summary = summarize_result(request_dict, result)
    run_name = name or f"Simulation {created_at[:19]}"
    tag_list = tags or []
    with _connect() as conn:
        conn.execute(
            """
            INSERT INTO simulations
                (id, created_at, name, tags_json, is_baseline, resilience_score, request_json, summary_json, result_json)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                run_id,
                created_at,
                run_name,
                json.dumps(tag_list),
                1 if is_baseline else 0,
                float(summary["resilience_score"]),
                json.dumps(request_dict),
                json.dumps(summary),
                json.dumps(result),
            ),
        )
    return {
        "id": run_id,
        "created_at": created_at,
        "name": run_name,
        "tags": tag_list,
        "is_baseline": is_baseline,
        "summary": summary,
    }


def list_simulations(
    limit: int = 50,
    offset: int = 0,
    search: str | None = None,
    tag: str | None = None,
    min_score: float | None = None,
    max_score: float | None = None,
) -> dict[str, Any]:
    init_db()
    clauses = []
    params: list[Any] = []
    if search:
        clauses.append("LOWER(name) LIKE ?")
        params.append(f"%{search.lower()}%")
    if min_score is not None:
        clauses.append("resilience_score >= ?")
        params.append(min_score)
    if max_score is not None:
        clauses.append("resilience_score <= ?")
        params.append(max_score)
    where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    with _connect() as conn:
        rows = conn.execute(
            f"""
            SELECT id, created_at, name, tags_json, is_baseline, summary_json
            FROM simulations
            {where}
            ORDER BY created_at DESC
            """,
            params,
        ).fetchall()
    items = []
    for row in rows:
        tags_val = json.loads(row["tags_json"])
        if tag and tag not in tags_val:
            continue
        items.append({
            "id": row["id"],
            "created_at": row["created_at"],
            "name": row["name"],
            "tags": tags_val,
            "is_baseline": bool(row["is_baseline"]),
            "summary": json.loads(row["summary_json"]),
        })
    total = len(items)
    return {"total": total, "limit": limit, "offset": offset, "items": items[offset : offset + limit]}


def get_simulation(run_id: str) -> dict[str, Any] | None:
    init_db()
    with _connect() as conn:
        row = conn.execute("SELECT * FROM simulations WHERE id = ?", (run_id,)).fetchone()
    if not row:
        return None
    return {
        "id": row["id"],
        "created_at": row["created_at"],
        "name": row["name"],
        "tags": json.loads(row["tags_json"]),
        "is_baseline": bool(row["is_baseline"]),
        "request": json.loads(row["request_json"]),
        "summary": json.loads(row["summary_json"]),
        "result": json.loads(row["result_json"]),
    }


def delete_simulation(run_id: str) -> bool:
    init_db()
    with _connect() as conn:
        cur = conn.execute("DELETE FROM simulations WHERE id = ?", (run_id,))
    return cur.rowcount > 0


# --- Saved Scenarios ---

def list_scenarios(category: str | None = None) -> list[dict[str, Any]]:
    init_db()
    with _connect() as conn:
        if category:
            rows = conn.execute(
                "SELECT * FROM scenarios WHERE category = ? ORDER BY is_builtin DESC, updated_at DESC",
                (category,),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM scenarios ORDER BY is_builtin DESC, updated_at DESC"
            ).fetchall()
    return [
        {
            "id": r["id"],
            "name": r["name"],
            "description": r["description"],
            "category": r["category"],
            "request": json.loads(r["request_json"]),
            "is_builtin": bool(r["is_builtin"]),
            "created_at": r["created_at"],
            "updated_at": r["updated_at"],
        }
        for r in rows
    ]


def get_scenario(scenario_id: str) -> dict[str, Any] | None:
    init_db()
    with _connect() as conn:
        r = conn.execute("SELECT * FROM scenarios WHERE id = ?", (scenario_id,)).fetchone()
    if not r:
        return None
    return {
        "id": r["id"],
        "name": r["name"],
        "description": r["description"],
        "category": r["category"],
        "request": json.loads(r["request_json"]),
        "is_builtin": bool(r["is_builtin"]),
        "created_at": r["created_at"],
        "updated_at": r["updated_at"],
    }


def create_scenario(name: str, description: str, category: str, request_dict: dict[str, Any]) -> dict[str, Any]:
    init_db()
    sc_id = f"sc-{uuid4().hex[:10]}"
    now = _utc_now()
    with _connect() as conn:
        conn.execute(
            """
            INSERT INTO scenarios (id, name, description, category, request_json, is_builtin, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, 0, ?, ?)
            """,
            (sc_id, name, description, category, json.dumps(request_dict), now, now),
        )
    return get_scenario(sc_id)


def update_scenario(
    scenario_id: str,
    name: str | None = None,
    description: str | None = None,
    category: str | None = None,
    request_dict: dict[str, Any] | None = None,
) -> dict[str, Any] | None:
    existing = get_scenario(scenario_id)
    if not existing:
        return None
    if existing["is_builtin"]:
        raise ValueError("Built-in scenarios cannot be modified; create a new scenario instead.")
    now = _utc_now()
    with _connect() as conn:
        conn.execute(
            """
            UPDATE scenarios
            SET name = ?, description = ?, category = ?, request_json = ?, updated_at = ?
            WHERE id = ?
            """,
            (
                name if name is not None else existing["name"],
                description if description is not None else existing["description"],
                category if category is not None else existing["category"],
                json.dumps(request_dict if request_dict is not None else existing["request"]),
                now,
                scenario_id,
            ),
        )
    return get_scenario(scenario_id)


def delete_scenario(scenario_id: str) -> bool:
    existing = get_scenario(scenario_id)
    if not existing:
        return False
    if existing["is_builtin"]:
        raise ValueError("Built-in scenarios cannot be deleted.")
    with _connect() as conn:
        cur = conn.execute("DELETE FROM scenarios WHERE id = ?", (scenario_id,))
    return cur.rowcount > 0


# --- Custom Materials Persistence ---

def persist_custom_material(record: dict[str, Any]) -> None:
    init_db()
    with _connect() as conn:
        conn.execute(
            """
            INSERT OR REPLACE INTO custom_materials (category, id, payload_json, created_at)
            VALUES (?, ?, ?, ?)
            """,
            (record["category"], record["id"], json.dumps(record), _utc_now()),
        )


# --- Reports Persistence ---

def save_report(report_record: dict[str, Any]) -> dict[str, Any]:
    init_db()
    with _connect() as conn:
        conn.execute(
            """
            INSERT INTO reports
                (id, title, project_name, author, status, tags_json, notes, source_type, source_run_id, payload_json, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                report_record["id"],
                report_record["title"],
                report_record["project_name"],
                report_record["author"],
                report_record["status"],
                json.dumps(report_record["tags"]),
                report_record["notes"],
                report_record["source_type"],
                report_record.get("source_run_id"),
                json.dumps(report_record["data"]),
                report_record["created_at"],
                report_record["updated_at"],
            ),
        )
    return report_record


def list_reports(project_name: str | None = None, tag: str | None = None, search: str | None = None) -> list[dict[str, Any]]:
    init_db()
    clauses = []
    params: list[Any] = []
    if project_name:
        clauses.append("project_name = ?")
        params.append(project_name)
    if search:
        clauses.append("(LOWER(title) LIKE ? OR LOWER(notes) LIKE ?)")
        params.extend([f"%{search.lower()}%", f"%{search.lower()}%"])
    where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    with _connect() as conn:
        rows = conn.execute(
            f"""
            SELECT id, title, project_name, author, status, tags_json, notes, source_type, source_run_id, created_at, updated_at
            FROM reports {where} ORDER BY created_at DESC
            """,
            params,
        ).fetchall()
    out = []
    for r in rows:
        tags_val = json.loads(r["tags_json"])
        if tag and tag not in tags_val:
            continue
        out.append({
            "id": r["id"],
            "title": r["title"],
            "project_name": r["project_name"],
            "author": r["author"],
            "status": r["status"],
            "tags": tags_val,
            "notes": r["notes"],
            "source_type": r["source_type"],
            "source_run_id": r["source_run_id"],
            "created_at": r["created_at"],
            "updated_at": r["updated_at"],
        })
    return out


def get_report(report_id: str) -> dict[str, Any] | None:
    init_db()
    with _connect() as conn:
        r = conn.execute("SELECT * FROM reports WHERE id = ?", (report_id,)).fetchone()
    if not r:
        return None
    return {
        "id": r["id"],
        "title": r["title"],
        "project_name": r["project_name"],
        "author": r["author"],
        "status": r["status"],
        "tags": json.loads(r["tags_json"]),
        "notes": r["notes"],
        "source_type": r["source_type"],
        "source_run_id": r["source_run_id"],
        "data": json.loads(r["payload_json"]),
        "created_at": r["created_at"],
        "updated_at": r["updated_at"],
    }


def update_report(
    report_id: str,
    title: str | None = None,
    notes: str | None = None,
    tags: list[str] | None = None,
    status: str | None = None,
) -> dict[str, Any] | None:
    existing = get_report(report_id)
    if not existing:
        return None
    now = _utc_now()
    with _connect() as conn:
        conn.execute(
            """
            UPDATE reports SET title = ?, notes = ?, tags_json = ?, status = ?, updated_at = ?
            WHERE id = ?
            """,
            (
                title if title is not None else existing["title"],
                notes if notes is not None else existing["notes"],
                json.dumps(tags if tags is not None else existing["tags"]),
                status if status is not None else existing["status"],
                now,
                report_id,
            ),
        )
    return get_report(report_id)


def delete_report(report_id: str) -> bool:
    init_db()
    with _connect() as conn:
        cur = conn.execute("DELETE FROM reports WHERE id = ?", (report_id,))
    return cur.rowcount > 0
