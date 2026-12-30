from typing import Any, Literal

from fastapi import FastAPI, HTTPException, Query, Response
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, ConfigDict, Field, model_validator

from .benchmarks import run_benchmarks
from .comparison import compare_designs
from .geometry import Building, Inputs, Upload, generate_mesh, load_mesh
from .materials_db import (
    CustomMaterialCreate,
    get_material,
    list_materials,
    register_custom_material,
)
from .reports import (
    build_comparison_report,
    build_simulation_report,
    export_report_csv,
    export_report_markdown,
)
from .risk_engine import Materials, evaluate
from .storage import (
    create_scenario,
    delete_report,
    delete_scenario,
    delete_simulation,
    get_report,
    get_scenario,
    get_simulation,
    init_db,
    list_reports,
    list_scenarios,
    list_simulations,
    persist_custom_material,
    save_report,
    save_simulation,
    update_report,
    update_scenario,
)
from .surge_solver import Surge, solve_surge
from .wind_solver import Wind, solve_wind

app = FastAPI(
    title="Wind and surge screening",
    version="2.0.0",
    description="360-degree aerodynamic wind, coastal storm-surge, overturning stability, material database, comparison, and report API.",
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000"],
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type"],
)

# Ensure SQLite schema and built-in scenarios are initialized at startup.
init_db()


class Simulation(Inputs):
    building: Building | None = None
    mesh: Upload | None = None
    wind: Wind = Field(default_factory=Wind)
    surge: Surge = Field(default_factory=Surge)
    materials: Materials = Field(default_factory=Materials)

    @model_validator(mode="after")
    def single_geometry(self):
        if (self.building is None) == (self.mesh is None):
            raise ValueError("Provide exactly one of building or mesh")
        return self


class HistoryCreate(Inputs):
    name: str | None = Field(None, max_length=120)
    tags: list[str] = Field(default_factory=list)
    is_baseline: bool = False
    simulation: Simulation


class ScenarioCreate(Inputs):
    name: str = Field(..., min_length=2, max_length=120)
    description: str = Field("", max_length=500)
    category: str = Field("custom", max_length=64)
    request: Simulation


class ScenarioUpdate(Inputs):
    name: str | None = Field(None, min_length=2, max_length=120)
    description: str | None = Field(None, max_length=500)
    category: str | None = Field(None, max_length=64)
    request: Simulation | None = None


class DesignTarget(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    label: str | None = Field(None, max_length=120)
    simulation: Simulation | None = None
    run_id: str | None = None
    scenario_id: str | None = None

    @model_validator(mode="after")
    def single_source(self):
        provided = sum(x is not None for x in (self.simulation, self.run_id, self.scenario_id))
        if provided != 1:
            raise ValueError("Provide exactly one of simulation, run_id, or scenario_id")
        return self


class CompareRequest(Inputs):
    baseline: DesignTarget
    modified: DesignTarget | None = None
    variants: list[DesignTarget] | None = None
    include_full_results: bool = False

    @model_validator(mode="after")
    def check_variants(self):
        if self.modified is None and not self.variants:
            raise ValueError("Provide either 'modified' or a non-empty 'variants' list")
        return self


class ReportCreate(Inputs):
    title: str = Field(..., min_length=2, max_length=160)
    project_name: str = Field("MDP Coastal Resilience", max_length=120)
    author: str = Field("Lead Computational Engineer", max_length=120)
    notes: str = Field("", max_length=2000)
    tags: list[str] = Field(default_factory=list)
    run_id: str | None = None
    simulation: Simulation | None = None
    comparison: CompareRequest | None = None

    @model_validator(mode="after")
    def single_report_source(self):
        provided = sum(x is not None for x in (self.run_id, self.simulation, self.comparison))
        if provided != 1:
            raise ValueError("Provide exactly one of run_id, simulation, or comparison")
        return self


class ReportUpdate(Inputs):
    title: str | None = Field(None, min_length=2, max_length=160)
    notes: str | None = Field(None, max_length=2000)
    tags: list[str] | None = None
    status: Literal["draft", "reviewed", "final"] | None = None


def _run_simulation_core(request: Simulation) -> dict[str, Any]:
    if request.mesh:
        try:
            mesh, b = load_mesh(request.mesh)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
    else:
        b = request.building
        mesh = generate_mesh(b)
    wind = solve_wind(mesh, b, request.wind, request.materials.glass, request.mesh is not None)
    surge = solve_surge(mesh, b, request.surge)
    risk = evaluate(
        wind,
        surge,
        request.materials,
        request.surge.shear_capacity_kn,
        building=b,
        overturning_capacity_kn_m=request.surge.overturning_capacity_kn_m,
    )
    if request.mesh:
        risk["warnings"].append("Imported loads use bounding dimensions and unmitigated reference coefficients.")
    return {"wind": wind, "surge": surge, "risk": risk}


def _resolve_target(target: DesignTarget, default_label: str) -> tuple[str, dict[str, Any]]:
    if target.simulation is not None:
        return target.label or default_label, _run_simulation_core(target.simulation)
    if target.run_id is not None:
        record = get_simulation(target.run_id)
        if not record:
            raise HTTPException(404, f"Simulation run '{target.run_id}' not found")
        return target.label or record["name"], record["result"]
    sc = get_scenario(target.scenario_id)
    if not sc:
        raise HTTPException(404, f"Scenario '{target.scenario_id}' not found")
    sim_req = Simulation.model_validate(sc["request"])
    return target.label or sc["name"], _run_simulation_core(sim_req)


# --- Health & Core Simulation ---

@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/simulate")
def simulate(
    request: Simulation,
    save: bool = Query(False, description="Persist this simulation run to SQLite history"),
    name: str | None = Query(None, max_length=120),
    is_baseline: bool = Query(False),
):
    result = _run_simulation_core(request)
    if save:
        meta = save_simulation(request.model_dump(), result, name=name, is_baseline=is_baseline)
        return {**result, "run_id": meta["id"]}
    return result


# --- Engineering Benchmarks ---

@app.get("/benchmarks")
def benchmarks(include_flow: bool = Query(True, description="Include full 3D wind and 2D surge solver V&V checks")):
    return run_benchmarks(include_flow_checks=include_flow)


# --- Building Material Database ---

@app.get("/materials")
def get_materials(
    category: Literal["glass_facades", "roof_panels", "structural_systems"] | None = Query(None),
    min_ultimate_kpa: float | None = Query(None, ge=0),
    coastal_rated: bool | None = Query(None),
):
    try:
        return list_materials(category=category, min_ultimate_kpa=min_ultimate_kpa, coastal_rated=coastal_rated)
    except KeyError as exc:
        raise HTTPException(404, str(exc)) from exc


@app.get("/materials/{category}/{material_id}")
def get_material_detail(category: str, material_id: str):
    try:
        return get_material(category, material_id)
    except KeyError as exc:
        raise HTTPException(404, str(exc)) from exc


@app.post("/materials", status_code=201)
def create_custom_material(payload: CustomMaterialCreate):
    try:
        record = register_custom_material(payload)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    persist_custom_material(record)
    return record


# --- Simulation History ---

@app.get("/history")
def get_history(
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    search: str | None = Query(None),
    tag: str | None = Query(None),
    min_score: float | None = Query(None, ge=0, le=100),
    max_score: float | None = Query(None, ge=0, le=100),
):
    return list_simulations(
        limit=limit, offset=offset, search=search, tag=tag, min_score=min_score, max_score=max_score
    )


@app.post("/history", status_code=201)
def run_and_save_history(payload: HistoryCreate):
    result = _run_simulation_core(payload.simulation)
    meta = save_simulation(
        payload.simulation.model_dump(),
        result,
        name=payload.name,
        tags=payload.tags,
        is_baseline=payload.is_baseline,
    )
    return {**meta, "result": result}


@app.get("/history/{run_id}")
def get_history_item(run_id: str):
    record = get_simulation(run_id)
    if not record:
        raise HTTPException(404, f"Simulation run '{run_id}' not found")
    return record


@app.delete("/history/{run_id}")
def remove_history_item(run_id: str):
    if not delete_simulation(run_id):
        raise HTTPException(404, f"Simulation run '{run_id}' not found")
    return {"deleted": True, "id": run_id}


# --- Saved Scenarios ---

@app.get("/scenarios")
def get_scenarios(category: str | None = Query(None)):
    return {"items": list_scenarios(category=category)}


@app.post("/scenarios", status_code=201)
def add_scenario(payload: ScenarioCreate):
    return create_scenario(
        name=payload.name,
        description=payload.description,
        category=payload.category,
        request_dict=payload.request.model_dump(),
    )


@app.get("/scenarios/{scenario_id}")
def get_scenario_detail(scenario_id: str):
    sc = get_scenario(scenario_id)
    if not sc:
        raise HTTPException(404, f"Scenario '{scenario_id}' not found")
    return sc


@app.put("/scenarios/{scenario_id}")
def edit_scenario(scenario_id: str, payload: ScenarioUpdate):
    try:
        updated = update_scenario(
            scenario_id,
            name=payload.name,
            description=payload.description,
            category=payload.category,
            request_dict=payload.request.model_dump() if payload.request is not None else None,
        )
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    if not updated:
        raise HTTPException(404, f"Scenario '{scenario_id}' not found")
    return updated


@app.delete("/scenarios/{scenario_id}")
def remove_scenario(scenario_id: str):
    try:
        deleted = delete_scenario(scenario_id)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    if not deleted:
        raise HTTPException(404, f"Scenario '{scenario_id}' not found")
    return {"deleted": True, "id": scenario_id}


@app.post("/scenarios/{scenario_id}/run")
def run_scenario(
    scenario_id: str,
    save: bool = Query(True, description="Save execution result to simulation history"),
):
    sc = get_scenario(scenario_id)
    if not sc:
        raise HTTPException(404, f"Scenario '{scenario_id}' not found")
    sim_req = Simulation.model_validate(sc["request"])
    result = _run_simulation_core(sim_req)
    out: dict[str, Any] = {"scenario": sc, "result": result}
    if save:
        meta = save_simulation(sim_req.model_dump(), result, name=sc["name"], tags=[sc["category"]])
        out["run_id"] = meta["id"]
    return out


# --- Baseline vs. Modified Design Comparisons ---

@app.post("/compare")
def compare(payload: CompareRequest):
    base_label, base_result = _resolve_target(payload.baseline, "Baseline")
    variant_targets: list[DesignTarget] = []
    if payload.modified is not None:
        variant_targets.append(payload.modified)
    if payload.variants:
        variant_targets.extend(payload.variants)
    resolved_variants = [
        _resolve_target(t, f"Modified #{idx + 1}") for idx, t in enumerate(variant_targets)
    ]
    return compare_designs(
        baseline_label=base_label,
        baseline_result=base_result,
        variants=resolved_variants,
        include_full_results=payload.include_full_results,
    )


# --- Report Data Management ---

@app.post("/reports", status_code=201)
def create_report(payload: ReportCreate):
    if payload.run_id is not None:
        record = get_simulation(payload.run_id)
        if not record:
            raise HTTPException(404, f"Simulation run '{payload.run_id}' not found")
        report = build_simulation_report(
            title=payload.title,
            project_name=payload.project_name,
            author=payload.author,
            notes=payload.notes,
            tags=payload.tags,
            request_dict=record["request"],
            result=record["result"],
            source_run_id=record["id"],
        )
    elif payload.simulation is not None:
        result = _run_simulation_core(payload.simulation)
        report = build_simulation_report(
            title=payload.title,
            project_name=payload.project_name,
            author=payload.author,
            notes=payload.notes,
            tags=payload.tags,
            request_dict=payload.simulation.model_dump(),
            result=result,
        )
    else:
        comp_data = compare(payload.comparison)
        report = build_comparison_report(
            title=payload.title,
            project_name=payload.project_name,
            author=payload.author,
            notes=payload.notes,
            tags=payload.tags,
            comparison_data=comp_data,
        )
    return save_report(report)


@app.get("/reports")
def get_reports(
    project_name: str | None = Query(None),
    tag: str | None = Query(None),
    search: str | None = Query(None),
):
    return {"items": list_reports(project_name=project_name, tag=tag, search=search)}


@app.get("/reports/{report_id}")
def get_report_detail(report_id: str):
    report = get_report(report_id)
    if not report:
        raise HTTPException(404, f"Report '{report_id}' not found")
    return report


@app.patch("/reports/{report_id}")
def patch_report(report_id: str, payload: ReportUpdate):
    updated = update_report(
        report_id,
        title=payload.title,
        notes=payload.notes,
        tags=payload.tags,
        status=payload.status,
    )
    if not updated:
        raise HTTPException(404, f"Report '{report_id}' not found")
    return updated


@app.delete("/reports/{report_id}")
def remove_report(report_id: str):
    if not delete_report(report_id):
        raise HTTPException(404, f"Report '{report_id}' not found")
    return {"deleted": True, "id": report_id}


@app.get("/reports/{report_id}/export")
def export_report(
    report_id: str,
    format: Literal["json", "markdown", "csv"] = Query("json"),
):
    report = get_report(report_id)
    if not report:
        raise HTTPException(404, f"Report '{report_id}' not found")
    if format == "json":
        return report
    if format == "markdown":
        md = export_report_markdown(report)
        return Response(
            content=md,
            media_type="text/markdown; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="{report_id}.md"'},
        )
    csv_text = export_report_csv(report)
    return Response(
        content=csv_text,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{report_id}.csv"'},
    )
