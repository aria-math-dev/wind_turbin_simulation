"""Multi-design comparison and parametric trade-off ranking engine."""

from __future__ import annotations

from pydantic import Field, model_validator

from .geometry import Building, Inputs, generate_mesh
from .materials import MATERIALS_DB
from .risk_engine import Materials, evaluate
from .storage import SimulationStore
from .surge_solver import Surge, solve_surge
from .wind_solver import Wind, surface_pressures, sweep_wind_360


class DesignCandidate(Inputs):
    name: str = Field(min_length=1, max_length=80)
    building: Building = Field(default_factory=Building)
    materials: Materials = Field(default_factory=Materials)


class CompareRequest(Inputs):
    candidates: list[DesignCandidate] | None = Field(None, min_length=2, max_length=10)
    simulation_ids: list[str] | None = Field(None, min_length=2, max_length=10)
    wind: Wind = Field(default_factory=Wind)
    surge: Surge = Field(default_factory=Surge)
    include_360_sweep: bool = False
    sweep_step_deg: float = Field(45.0, ge=15.0, le=90.0)

    @model_validator(mode="after")
    def validate_source(self):
        if (self.candidates is None) == (self.simulation_ids is None):
            raise ValueError("Provide exactly one of candidates or simulation_ids")
        return self


def _pct_delta(val: float, base: float) -> float:
    if abs(base) < 1e-9:
        return 0.0
    return round(100.0 * (val - base) / abs(base), 2)


def compare_designs(req: CompareRequest, store: SimulationStore | None = None) -> dict:
    entries: list[dict] = []

    if req.candidates is not None:
        for cand in req.candidates:
            mesh = generate_mesh(cand.building)
            wind_res = surface_pressures(mesh, cand.building, req.wind, cand.materials.glass)
            surge_res = solve_surge(mesh, cand.building, req.surge, wind_angle_deg=req.wind.angle_deg)
            risk_res = evaluate(
                wind_res,
                surge_res,
                cand.materials,
                req.surge.shear_capacity_kn,
                req.surge.moment_capacity_kn_m,
                building=cand.building,
            )
            sweep = (
                sweep_wind_360(mesh, cand.building, req.wind, cand.materials.glass, step_deg=req.sweep_step_deg)
                if req.include_360_sweep
                else None
            )
            est_cost = MATERIALS_DB.estimate_envelope_cost_usd(
                cand.building, cand.materials.glass, cand.materials.roof
            )
            summary = risk_res["structural_summary"]
            entries.append({
                "name": cand.name,
                "resilience_score": risk_res["resilience_score"],
                "risk_rating": risk_res["risk_rating"],
                "breached": wind_res["breached"],
                "peak_suction_kpa": wind_res["peak_suction_kpa"],
                "wind_base_shear_kn": summary["wind_base_shear_kn"],
                "surge_base_shear_kn": summary["surge_base_shear_kn"],
                "combined_base_shear_kn": summary["combined_base_shear_kn"],
                "wind_overturning_moment_kn_m": summary["wind_overturning_moment_kn_m"],
                "surge_overturning_moment_kn_m": summary["surge_overturning_moment_kn_m"],
                "combined_overturning_moment_kn_m": summary["combined_overturning_moment_kn_m"],
                "critical_zone_count": len(risk_res["critical_zones"]),
                "estimated_envelope_cost_usd": est_cost,
                "sweep_max_suction_kpa": sweep["max_suction_kpa"] if sweep else None,
                "sweep_critical_angle_deg": sweep["critical_angle_suction_deg"] if sweep else None,
                "recommendations": risk_res["recommendations"],
            })
    else:
        assert store is not None and req.simulation_ids is not None
        for sim_id in req.simulation_ids:
            record = store.get(sim_id)
            if record is None:
                raise KeyError(f"Simulation '{sim_id}' not found")
            res = record["result"]
            risk = res["risk"]
            wind = res["wind"]
            summary = risk["structural_summary"]
            req_b = record["request"].get("building")
            req_m = record["request"].get("materials", {})
            est_cost = None
            if req_b:
                try:
                    est_cost = MATERIALS_DB.estimate_envelope_cost_usd(
                        Building(**req_b),
                        req_m.get("glass", "annealed_6mm"),
                        req_m.get("roof", "corrugated_metal_standard_screws"),
                    )
                except Exception:
                    est_cost = None
            entries.append({
                "name": record["label"] or sim_id[:8],
                "simulation_id": sim_id,
                "resilience_score": risk["resilience_score"],
                "risk_rating": risk["risk_rating"],
                "breached": wind["breached"],
                "peak_suction_kpa": wind["peak_suction_kpa"],
                "wind_base_shear_kn": summary["wind_base_shear_kn"],
                "surge_base_shear_kn": summary["surge_base_shear_kn"],
                "combined_base_shear_kn": summary["combined_base_shear_kn"],
                "wind_overturning_moment_kn_m": summary["wind_overturning_moment_kn_m"],
                "surge_overturning_moment_kn_m": summary["surge_overturning_moment_kn_m"],
                "combined_overturning_moment_kn_m": summary["combined_overturning_moment_kn_m"],
                "critical_zone_count": len(risk["critical_zones"]),
                "estimated_envelope_cost_usd": est_cost,
                "sweep_max_suction_kpa": None,
                "sweep_critical_angle_deg": None,
                "recommendations": risk.get("recommendations", []),
            })

    baseline = entries[0]
    for item in entries:
        item["deltas_vs_baseline"] = {
            "resilience_score_pts": round(item["resilience_score"] - baseline["resilience_score"], 2),
            "peak_suction_pct": _pct_delta(item["peak_suction_kpa"], baseline["peak_suction_kpa"]),
            "combined_base_shear_pct": _pct_delta(item["combined_base_shear_kn"], baseline["combined_base_shear_kn"]),
            "combined_moment_pct": _pct_delta(item["combined_overturning_moment_kn_m"], baseline["combined_overturning_moment_kn_m"]),
            "cost_delta_usd": (
                round(item["estimated_envelope_cost_usd"] - baseline["estimated_envelope_cost_usd"], 2)
                if item["estimated_envelope_cost_usd"] is not None and baseline["estimated_envelope_cost_usd"] is not None
                else None
            ),
        }

    ranked = sorted(
        entries,
        key=lambda e: (
            -e["resilience_score"],
            int(e["breached"]),
            e["combined_overturning_moment_kn_m"],
            e["peak_suction_kpa"],
        ),
    )
    for idx, item in enumerate(ranked, start=1):
        item["rank"] = idx

    return {
        "baseline": baseline["name"],
        "recommended": ranked[0]["name"],
        "hazard": {
            "wind_speed_m_s": req.wind.speed_m_s,
            "wind_angle_deg": float(req.wind.angle_deg) % 360.0,
            "terrain": req.wind.terrain,
            "standard": req.wind.standard,
            "surge_depth_m": req.surge.depth_m,
            "surge_froude": req.surge.froude,
        },
        "rankings": ranked,
    }
