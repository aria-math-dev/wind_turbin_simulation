"""Baseline versus modified structural design comparison engine."""

from __future__ import annotations

from typing import Any


def extract_metrics(result: dict[str, Any]) -> dict[str, Any]:
    surfaces = result["wind"]["surfaces"]
    roof_suctions = [-s["pressure_kpa"] for s in surfaces if s["zone"].startswith("roof") and s["pressure_kpa"] < 0]
    wall_pressures = [abs(s["pressure_kpa"]) for s in surfaces if not s["zone"].startswith("roof")]
    critical = result["risk"]["critical_zones"]
    worst_util = max((c["utilization"] for c in critical), default=0.0)
    return {
        "resilience_score": float(result["risk"]["resilience_score"]),
        "breached": bool(result["wind"]["breached"]),
        "peak_roof_suction_kpa": round(max(roof_suctions, default=0.0), 3),
        "peak_wall_pressure_kpa": round(max(wall_pressures, default=0.0), 3),
        "wind_base_shear_kn": float(result["wind"]["overturning"]["resultant_shear_kn"]),
        "wind_overturning_kn_m": float(result["wind"]["overturning"]["total_overturning_moment_kn_m"]),
        "surge_base_shear_kn": round(float(result["surge"]["base_shear_kn"]), 3),
        "surge_overturning_kn_m": float(result["surge"]["overturning"]["total_overturning_moment_kn_m"]),
        "combined_overturning_kn_m": float(result["risk"]["overturning"]["combined_moment_kn_m"]),
        "overturning_fos": result["risk"]["overturning"].get("factor_of_safety"),
        "critical_zone_count": len(critical),
        "worst_utilization": round(float(worst_util), 4),
        "estimated_cost_index_usd": result["risk"].get("material_summary", {}).get("estimated_cost_index_usd"),
    }


def _delta(base: float | None, mod: float | None) -> dict[str, float | None]:
    if base is None or mod is None:
        return {"absolute": None, "percent": None}
    diff = mod - base
    pct = (diff / abs(base) * 100.0) if abs(base) > 1e-9 else (0.0 if abs(diff) <= 1e-9 else None)
    return {
        "absolute": round(diff, 3),
        "percent": round(pct, 2) if pct is not None else None,
    }


def compare_two(
    baseline_label: str,
    baseline_result: dict[str, Any],
    modified_label: str,
    modified_result: dict[str, Any],
) -> dict[str, Any]:
    bm = extract_metrics(baseline_result)
    mm = extract_metrics(modified_result)

    deltas = {
        "resilience_score": _delta(bm["resilience_score"], mm["resilience_score"]),
        "peak_roof_suction_kpa": _delta(bm["peak_roof_suction_kpa"], mm["peak_roof_suction_kpa"]),
        "peak_wall_pressure_kpa": _delta(bm["peak_wall_pressure_kpa"], mm["peak_wall_pressure_kpa"]),
        "wind_base_shear_kn": _delta(bm["wind_base_shear_kn"], mm["wind_base_shear_kn"]),
        "wind_overturning_kn_m": _delta(bm["wind_overturning_kn_m"], mm["wind_overturning_kn_m"]),
        "surge_base_shear_kn": _delta(bm["surge_base_shear_kn"], mm["surge_base_shear_kn"]),
        "surge_overturning_kn_m": _delta(bm["surge_overturning_kn_m"], mm["surge_overturning_kn_m"]),
        "combined_overturning_kn_m": _delta(bm["combined_overturning_kn_m"], mm["combined_overturning_kn_m"]),
        "overturning_fos": _delta(bm["overturning_fos"], mm["overturning_fos"]),
        "critical_zone_count": _delta(float(bm["critical_zone_count"]), float(mm["critical_zone_count"])),
        "estimated_cost_index_usd": _delta(bm["estimated_cost_index_usd"], mm["estimated_cost_index_usd"]),
    }

    improvements: list[str] = []
    regressions: list[str] = []

    if (deltas["resilience_score"]["absolute"] or 0) > 0:
        improvements.append(f"Resilience score improved by +{deltas['resilience_score']['absolute']:.1f} pts.")
    elif (deltas["resilience_score"]["absolute"] or 0) < 0:
        regressions.append(f"Resilience score decreased by {deltas['resilience_score']['absolute']:.1f} pts.")

    if bm["breached"] and not mm["breached"]:
        improvements.append("Eliminated windward glazing envelope breach.")
    elif not bm["breached"] and mm["breached"]:
        regressions.append("Introduced windward glazing envelope breach.")

    if (deltas["peak_roof_suction_kpa"]["percent"] or 0) < -1.0:
        improvements.append(f"Peak roof suction reduced by {abs(deltas['peak_roof_suction_kpa']['percent']):.1f}%.")
    elif (deltas["peak_roof_suction_kpa"]["percent"] or 0) > 1.0:
        regressions.append(f"Peak roof suction increased by {deltas['peak_roof_suction_kpa']['percent']:.1f}%.")

    if (deltas["surge_base_shear_kn"]["percent"] or 0) < -1.0:
        improvements.append(f"Storm-surge base shear reduced by {abs(deltas['surge_base_shear_kn']['percent']):.1f}%.")
    elif (deltas["surge_base_shear_kn"]["percent"] or 0) > 1.0:
        regressions.append(f"Storm-surge base shear increased by {deltas['surge_base_shear_kn']['percent']:.1f}%.")

    if (deltas["combined_overturning_kn_m"]["percent"] or 0) < -1.0:
        improvements.append(
            f"Combined overturning moment reduced by {abs(deltas['combined_overturning_kn_m']['percent']):.1f}%."
        )
    elif (deltas["combined_overturning_kn_m"]["percent"] or 0) > 1.0:
        regressions.append(
            f"Combined overturning moment increased by {deltas['combined_overturning_kn_m']['percent']:.1f}%."
        )

    if mm["resilience_score"] > bm["resilience_score"]:
        verdict = "improved"
    elif mm["resilience_score"] < bm["resilience_score"]:
        verdict = "regressed"
    elif mm["combined_overturning_kn_m"] < bm["combined_overturning_kn_m"]:
        verdict = "improved"
    else:
        verdict = "equivalent"

    return {
        "label": modified_label,
        "verdict": verdict,
        "baseline_metrics": bm,
        "modified_metrics": mm,
        "deltas": deltas,
        "improvements": improvements,
        "regressions": regressions,
    }


def compare_designs(
    baseline_label: str,
    baseline_result: dict[str, Any],
    variants: list[tuple[str, dict[str, Any]]],
    include_full_results: bool = False,
) -> dict[str, Any]:
    comparisons = []
    for label, res in variants:
        entry = compare_two(baseline_label, baseline_result, label, res)
        if include_full_results:
            entry["result"] = res
        comparisons.append(entry)

    # Rank all designs (baseline + variants) by resilience_score desc, combined_overturning asc.
    ranking_pool = [(baseline_label, extract_metrics(baseline_result))]
    ranking_pool.extend((c["label"], c["modified_metrics"]) for c in comparisons)
    ranked = sorted(
        ranking_pool,
        key=lambda item: (-item[1]["resilience_score"], item[1]["combined_overturning_kn_m"]),
    )

    payload: dict[str, Any] = {
        "baseline_label": baseline_label,
        "baseline_metrics": extract_metrics(baseline_result),
        "comparisons": comparisons,
        "ranking": [
            {
                "rank": idx + 1,
                "label": lbl,
                "resilience_score": m["resilience_score"],
                "combined_overturning_kn_m": m["combined_overturning_kn_m"],
                "peak_roof_suction_kpa": m["peak_roof_suction_kpa"],
                "surge_base_shear_kn": m["surge_base_shear_kn"],
            }
            for idx, (lbl, m) in enumerate(ranked)
        ],
        "recommended_design": ranked[0][0],
    }
    if include_full_results:
        payload["baseline_result"] = baseline_result
    return payload
