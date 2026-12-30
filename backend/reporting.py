"""Engineering report generator supporting JSON, Markdown, and CSV exports."""

from __future__ import annotations

import csv
import io
from datetime import datetime, timezone


def build_json_report(
    request_payload: dict,
    result_payload: dict,
    *,
    simulation_id: str | None = None,
    label: str | None = None,
    created_at: str | None = None,
) -> dict:
    wind = result_payload["wind"]
    surge = result_payload["surge"]
    risk = result_payload["risk"]
    summary = risk["structural_summary"]

    return {
        "report_version": "1.0.0",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "simulation_id": simulation_id,
        "label": label,
        "simulated_at": created_at,
        "executive_summary": {
            "resilience_score": risk["resilience_score"],
            "risk_rating": risk["risk_rating"],
            "envelope_breached": wind["breached"],
            "surge_assessed": risk["surge_assessed"],
            "moment_assessed": risk["moment_assessed"],
            "critical_exceedance_count": len(risk["critical_zones"]),
            "governing_zone": risk["critical_zones"][0]["zone"] if risk["critical_zones"] else "none",
        },
        "design_basis": {
            "standards": ["IS 875 (Part 3):2015", "ASCE 7-22", "FEMA P-55"],
            "active_wind_standard": wind.get("standard", "is875"),
            "inputs": {k: v for k, v in request_payload.items() if k != "mesh"},
            "mesh_uploaded": "mesh" in request_payload and request_payload["mesh"] is not None,
        },
        "wind_assessment": {
            "global_load_model": wind.get("global_load_model", "legacy"),
            "angle_deg": wind.get("angle_deg", 0.0),
            "peak_suction_kpa": wind.get("peak_suction_kpa", 0.0),
            "peak_pressure_kpa": wind.get("peak_pressure_kpa", 0.0),
            "drag_force_kn": wind.get("drag_force_kn", 0.0),
            "crosswind_force_kn": wind.get("crosswind_force_kn", 0.0),
            "uplift_force_kn": wind.get("uplift_force_kn", 0.0),
            "base_shear_kn": wind.get("base_shear_kn", 0.0),
            "overturning_moment_kn_m": wind.get("overturning_moment_kn_m", 0.0),
            "torsional_moment_kn_m": wind.get("torsional_moment_kn_m", 0.0),
            "moment_lever_arm_m": wind.get("moment_lever_arm_m", 0.0),
            "surfaces": wind["surfaces"],
            "solver_diagnostics": wind.get("solver_diagnostics"),
        },
        "surge_assessment": {
            "angle_deg": surge.get("angle_deg", 0.0),
            "approach_speed_m_s": surge["approach_speed_m_s"],
            "max_runup_depth_m": surge["grid"]["max_depth_m"],
            "hydrodynamic_base_shear_kn": surge["hydrodynamic_base_shear_kn"],
            "hydrostatic_kn": surge["hydrostatic_kn"],
            "breaking_wave_kn": surge.get("breaking_wave_kn", 0.0),
            "debris_impact_kn": surge.get("debris_impact_kn", 0.0),
            "buoyancy_kn": surge.get("buoyancy_kn", 0.0),
            "base_shear_kn": surge["base_shear_kn"],
            "total_extreme_base_shear_kn": surge.get("total_extreme_base_shear_kn", surge["base_shear_kn"]),
            "overturning_moment_kn_m": surge.get("overturning_moment_kn_m", 0.0),
            "moment_lever_arm_m": surge.get("moment_lever_arm_m", 0.0),
            "solver_diagnostics": surge["grid"].get("solver_diagnostics"),
        },
        "structural_combined": summary,
        "critical_zones": risk["critical_zones"],
        "recommendations": risk.get("recommendations", []),
        "warnings": risk.get("warnings", []),
        "assumptions_and_caveats": [
            "Screening-level computational engineering estimate; not a substitute for wind-tunnel testing or stamped structural code compliance.",
            "Wind flow field uses a 48x32x32 Jacobi-Preconditioned Conjugate Gradient (PCG) potential-flow solver with empirical wake deficit; facade/roof pressures follow code Cp envelopes.",
            "Shallow-water surge run-up uses a 40x30 flat-bed 2nd-order SSP-RK2 Rusanov solver with Kurganov-Petrova wet/dry desingularization.",
            "Combined shear and overturning moments sum 3D world-frame wind and storm-surge vectors about grade (z = 0).",
        ],
    }


def build_markdown_report(report: dict) -> str:
    ex = report["executive_summary"]
    w = report["wind_assessment"]
    s = report["surge_assessment"]
    st = report["structural_combined"]
    title = report["label"] or (report["simulation_id"] or "Inline Run")

    lines = [
        f"# MDP Structural Wind & Coastal Surge Report — {title}",
        "",
        f"- **Generated (UTC):** {report['generated_at']}",
        f"- **Simulation ID:** `{report['simulation_id'] or 'ephemeral'}`",
        f"- **Active Wind Standard:** `{report['design_basis']['active_wind_standard'].upper()}`",
        f"- **Resilience Score:** **{ex['resilience_score']} / 100** (`{ex['risk_rating'].upper()}`)",
        f"- **Windward Glazing Breach:** {'YES' if ex['envelope_breached'] else 'No'}",
        "",
        "## 1. Combined Structural Load Summary",
        "",
        "| Metric | Wind | Storm Surge | Combined (3D Vector) |",
        "| :--- | ---: | ---: | ---: |",
        f"| Horizontal Base Shear (kN) | {st['wind_base_shear_kn']:.2f} | {st['surge_base_shear_kn']:.2f} | **{st['combined_base_shear_kn']:.2f}** |",
        f"| Overturning Moment (kN*m) | {st['wind_overturning_moment_kn_m']:.2f} | {st['surge_overturning_moment_kn_m']:.2f} | **{st['combined_overturning_moment_kn_m']:.2f}** |",
        f"| Vertical Uplift / Buoyancy (kN) | {w['uplift_force_kn']:.2f} | {s['buoyancy_kn']:.2f} | **{st['combined_uplift_and_buoyancy_kn']:.2f}** |",
        "",
    ]
    if st.get("overturning_safety_factor") is not None:
        lines.append(
            f"- **Overturning Stability Factor of Safety:** `{st['overturning_safety_factor']:.2f}` "
            f"(Restoring Moment: `{st['restoring_moment_kn_m']:.2f}` kN*m)"
        )
        lines.append("")

    lines.extend([
        f"## 2. Wind Zone Pressures (Azimuth {w['angle_deg']:.1f} deg)",
        "",
        "| Zone | External Cp | Net Pressure (kPa) | Sample Point (x, y, z m) |",
        "| :--- | ---: | ---: | :--- |",
    ])
    for surf in w["surfaces"]:
        pt = ", ".join(f"{v:.2f}" for v in surf["point_m"])
        lines.append(f"| `{surf['zone']}` | {surf['cp']:+.2f} | {surf['pressure_kpa']:+.3f} | ({pt}) |")

    lines.extend([
        "",
        f"## 3. Storm-Surge Forces (Approach {s['angle_deg']:.1f} deg)",
        "",
        f"- **Approach Velocity:** {s['approach_speed_m_s']:.2f} m/s (Max transient run-up depth: {s['max_runup_depth_m']:.2f} m)",
        f"- **Hydrodynamic Drag:** {s['hydrodynamic_base_shear_kn']:.2f} kN",
        f"- **Hydrostatic Wall Load:** {s['hydrostatic_kn']:.2f} kN",
        f"- **Breaking Wave Slam (FEMA P-55):** {s['breaking_wave_kn']:.2f} kN",
        f"- **Debris Impact Load:** {s['debris_impact_kn']:.2f} kN",
        f"- **Surge Overturning Moment:** {s['overturning_moment_kn_m']:.2f} kN*m (Lever arm: {s['moment_lever_arm_m']:.2f} m)",
        "",
        "## 4. Critical Exceedances & Recommendations",
        "",
    ])
    if report["critical_zones"]:
        for cz in report["critical_zones"]:
            lines.append(f"- **`{cz['zone']}`** — `{cz['severity'].upper()}` (utilization `{cz['utilization']:.2f}x`)")
    else:
        lines.append("- No onset or ultimate structural exceedances detected.")

    if report["recommendations"]:
        lines.append("")
        lines.append("### Engineering Recommendations")
        for rec in report["recommendations"]:
            lines.append(f"- {rec}")

    if report["warnings"]:
        lines.append("")
        lines.append("### Warnings")
        for warn in report["warnings"]:
            lines.append(f"- {warn}")

    lines.append("")
    return "\n".join(lines)


def build_csv_report(report: dict) -> str:
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["section", "name", "metric", "value", "unit"])
    ex = report["executive_summary"]
    st = report["structural_combined"]
    w = report["wind_assessment"]
    s = report["surge_assessment"]

    writer.writerow(["summary", "resilience", "score", ex["resilience_score"], "0-100"])
    writer.writerow(["summary", "envelope", "breached", ex["envelope_breached"], "bool"])
    writer.writerow(["structural", "wind", "base_shear", st["wind_base_shear_kn"], "kN"])
    writer.writerow(["structural", "surge", "base_shear", st["surge_base_shear_kn"], "kN"])
    writer.writerow(["structural", "combined", "base_shear", st["combined_base_shear_kn"], "kN"])
    writer.writerow(["structural", "wind", "overturning_moment", st["wind_overturning_moment_kn_m"], "kN*m"])
    writer.writerow(["structural", "surge", "overturning_moment", st["surge_overturning_moment_kn_m"], "kN*m"])
    writer.writerow(["structural", "combined", "overturning_moment", st["combined_overturning_moment_kn_m"], "kN*m"])
    writer.writerow(["wind", "global", "uplift_force", w["uplift_force_kn"], "kN"])
    writer.writerow(["surge", "global", "buoyancy", s["buoyancy_kn"], "kN"])
    writer.writerow(["surge", "global", "breaking_wave", s["breaking_wave_kn"], "kN"])
    writer.writerow(["surge", "global", "debris_impact", s["debris_impact_kn"], "kN"])
    for surf in w["surfaces"]:
        writer.writerow(["wind_zone", surf["zone"], "cp", surf["cp"], "dimensionless"])
        writer.writerow(["wind_zone", surf["zone"], "net_pressure", surf["pressure_kpa"], "kPa"])
    for warning in report["warnings"]:
        writer.writerow(["scope", "limitations", "warning", warning, ""])
    return buf.getvalue()
