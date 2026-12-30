"""Engineering report builder and multi-format exporter (JSON, Markdown, CSV)."""

from __future__ import annotations

import csv
import io
from datetime import datetime, timezone
from typing import Any
from uuid import uuid4


def _rating_band(score: float) -> str:
    if score >= 80:
        return "Robust"
    if score >= 60:
        return "Resilient"
    if score >= 35:
        return "Moderate Risk"
    if score > 0:
        return "High Risk"
    return "Critical"


def _recommendations(result: dict[str, Any]) -> list[str]:
    recs: list[str] = []
    if result["wind"]["breached"]:
        recs.append("Upgrade glazing to cyclone-rated laminated IGU (>=12 mm) to prevent windward envelope breach.")
    roof_crit = [z for z in result["risk"]["critical_zones"] if z["zone"].startswith("roof")]
    if roof_crit:
        recs.append("Add corner chamfering (10% of breadth), gable/hip roof pitch (20-30 deg), or cyclone-clipped standing-seam / RCC roofing to reduce roof suction.")
    if result["surge"]["hydrostatic_kn"] > 0:
        recs.append("Elevate the ground floor on circular RCC stilts above surge stillwater depth to eliminate unbalanced hydrostatic wall pressure.")
    fos = result["risk"]["overturning"].get("factor_of_safety")
    if fos is not None and fos < 1.5:
        recs.append("Increase foundation hold-down / pile anchorage capacity: indicative overturning factor of safety is below 1.5.")
    if not recs:
        recs.append("Envelope and lateral load screening passed configured thresholds; proceed to detailed code-compliant structural design.")
    return recs


def build_simulation_report(
    title: str,
    project_name: str,
    author: str,
    notes: str,
    tags: list[str],
    request_dict: dict[str, Any],
    result: dict[str, Any],
    source_run_id: str | None = None,
) -> dict[str, Any]:
    now = datetime.now(timezone.utc).isoformat()
    score = float(result["risk"]["resilience_score"])
    data = {
        "executive_summary": {
            "resilience_score": score,
            "rating_band": _rating_band(score),
            "envelope_breached": result["wind"]["breached"],
            "surge_assessed": result["risk"]["surge_assessed"],
            "overturning_assessed": result["risk"].get("overturning_assessed", False),
            "critical_zone_count": len(result["risk"]["critical_zones"]),
            "recommendations": _recommendations(result),
        },
        "inputs": request_dict,
        "materials": result["risk"].get("material_summary", {}),
        "wind_summary": {
            "direction_deg": result["wind"].get("direction_deg", 0.0),
            "direction_vector": result["wind"].get("direction_vector", [1.0, 0.0, 0.0]),
            "breached": result["wind"]["breached"],
            "overturning": result["wind"]["overturning"],
            "solver": result["wind"].get("solver", {}),
            "surfaces": result["wind"]["surfaces"],
        },
        "surge_summary": {
            "direction_deg": result["surge"].get("direction_deg", 0.0),
            "approach_speed_m_s": result["surge"]["approach_speed_m_s"],
            "hydrodynamic_base_shear_kn": result["surge"]["hydrodynamic_base_shear_kn"],
            "hydrostatic_kn": result["surge"]["hydrostatic_kn"],
            "base_shear_kn": result["surge"]["base_shear_kn"],
            "max_depth_m": result["surge"]["grid"]["max_depth_m"],
            "overturning": result["surge"]["overturning"],
            "wave_and_debris": result["surge"].get("wave_and_debris", {}),
            "solver": result["surge"].get("solver", {}),
        },
        "combined_stability": result["risk"]["overturning"],
        "critical_zones": result["risk"]["critical_zones"],
        "warnings": result["risk"]["warnings"],
        "standards": ["IS 875 (Part 3):2015", "ASCE 7-22", "FEMA P-55"],
    }
    return {
        "id": f"rep-{uuid4().hex[:12]}",
        "title": title,
        "project_name": project_name,
        "author": author,
        "status": "draft",
        "tags": tags,
        "notes": notes,
        "source_type": "simulation",
        "source_run_id": source_run_id,
        "data": data,
        "created_at": now,
        "updated_at": now,
    }


def build_comparison_report(
    title: str,
    project_name: str,
    author: str,
    notes: str,
    tags: list[str],
    comparison_data: dict[str, Any],
) -> dict[str, Any]:
    now = datetime.now(timezone.utc).isoformat()
    return {
        "id": f"rep-{uuid4().hex[:12]}",
        "title": title,
        "project_name": project_name,
        "author": author,
        "status": "draft",
        "tags": tags,
        "notes": notes,
        "source_type": "comparison",
        "source_run_id": None,
        "data": {
            "comparison": comparison_data,
            "standards": ["IS 875 (Part 3):2015", "ASCE 7-22", "FEMA P-55"],
        },
        "created_at": now,
        "updated_at": now,
    }


def export_report_markdown(report: dict[str, Any]) -> str:
    lines = [
        f"# {report['title']}",
        "",
        f"- **Report ID:** `{report['id']}`",
        f"- **Project:** {report['project_name']}",
        f"- **Author:** {report['author']}",
        f"- **Status:** {report['status']}",
        f"- **Created (UTC):** {report['created_at']}",
        f"- **Tags:** {', '.join(report['tags']) if report['tags'] else 'None'}",
        "",
    ]
    if report["notes"]:
        lines.extend(["## Notes", "", report["notes"], ""])

    data = report["data"]
    if report["source_type"] == "simulation":
        es = data["executive_summary"]
        ot = data["combined_stability"]
        lines.extend([
            "## Executive Summary",
            "",
            f"- **Resilience Score:** {es['resilience_score']} / 100 ({es['rating_band']})",
            f"- **Windward Breach:** {'Yes' if es['envelope_breached'] else 'No'}",
            f"- **Combined Overturning Moment:** {ot['combined_moment_kn_m']} kN*m "
            f"(Wind: {ot['wind_moment_kn_m']} kN*m, Surge: {ot['surge_moment_kn_m']} kN*m)",
            f"- **Indicative Overturning FoS:** {ot.get('factor_of_safety', 'N/A')}",
            "",
            "## Surface Pressure Envelope",
            "",
            "| Zone | External Cp | Net Pressure (kPa) | Sample Point (m) |",
            "| :--- | :---: | :---: | :--- |",
        ])
        for s in data["wind_summary"]["surfaces"]:
            pt = ", ".join(f"{v:.2f}" for v in s["point_m"])
            lines.append(f"| `{s['zone']}` | {s['cp']:.2f} | {s['pressure_kpa']:.3f} | ({pt}) |")
        lines.extend(["", "## Engineering Recommendations", ""])
        for rec in es["recommendations"]:
            lines.append(f"- {rec}")
    else:
        comp = data["comparison"]
        lines.extend([
            "## Design Comparison Ranking",
            "",
            f"- **Recommended Design:** `{comp['recommended_design']}`",
            "",
            "| Rank | Design | Resilience Score | Combined Overturning (kN*m) | Peak Roof Suction (kPa) | Surge Base Shear (kN) |",
            "| :---: | :--- | :---: | :---: | :---: | :---: |",
        ])
        for row in comp["ranking"]:
            lines.append(
                f"| {row['rank']} | {row['label']} | {row['resilience_score']} | "
                f"{row['combined_overturning_kn_m']} | {row['peak_roof_suction_kpa']} | {row['surge_base_shear_kn']} |"
            )

    lines.extend(["", "---", "*Screening estimate per IS 875 (Part 3):2015, ASCE 7-22, and FEMA P-55.*", ""])
    return "\n".join(lines)


def export_report_csv(report: dict[str, Any]) -> str:
    buf = io.StringIO()
    writer = csv.writer(buf)
    data = report["data"]
    if report["source_type"] == "simulation":
        writer.writerow(["zone", "cp", "pressure_kpa", "x_m", "y_m", "z_m"])
        for s in data["wind_summary"]["surfaces"]:
            writer.writerow([s["zone"], s["cp"], s["pressure_kpa"], *s["point_m"]])
    else:
        writer.writerow(["rank", "label", "resilience_score", "combined_overturning_kn_m", "peak_roof_suction_kpa", "surge_base_shear_kn"])
        for row in data["comparison"]["ranking"]:
            writer.writerow([
                row["rank"],
                row["label"],
                row["resilience_score"],
                row["combined_overturning_kn_m"],
                row["peak_roof_suction_kpa"],
                row["surge_base_shear_kn"],
            ])
    return buf.getvalue()
