"""MDP Computational Wind & Coastal Surge Engineering FastAPI Backend."""

from typing import Literal

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import PlainTextResponse
from pydantic import Field, model_validator

from .limits import BodyLimit
from .comparison import CompareRequest, compare_designs
from .geometry import Building, Inputs, Upload, generate_mesh, load_mesh
from .materials import MATERIALS_DB, CustomMaterialRequest, MaterialCategory
from .reporting import build_csv_report, build_json_report, build_markdown_report
from .risk_engine import Materials, evaluate
from .storage import SIMULATION_STORE
from .surge_solver import Surge, solve_surge
from .wind_solver import Wind, solve_wind, sweep_wind_360

API_VERSION = "2.0.0"

app = FastAPI(
    title="MDP Wind & Coastal Surge Engineering API",
    version=API_VERSION,
    description=(
        "360-degree boundary-layer wind physics, coastal storm-surge loading, "
        "3D overturning moments, material databases, simulation history, "
        "design comparisons, and engineering report APIs."
    ),
)
app.add_middleware(BodyLimit)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000"],
    allow_methods=["GET", "POST", "DELETE"],
    allow_headers=["Content-Type"],
)


class Simulation(Inputs):
    building: Building | None = None
    mesh: Upload | None = None
    wind: Wind = Field(default_factory=Wind)
    surge: Surge = Field(default_factory=Surge)
    materials: Materials = Field(default_factory=Materials)
    label: str | None = Field(None, max_length=120)
    save_history: bool = False

    @model_validator(mode="after")
    def single_geometry(self):
        if (self.building is None) == (self.mesh is None):
            raise ValueError("Provide exactly one of building or mesh")
        return self


class WindSweepRequest(Inputs):
    building: Building | None = None
    mesh: Upload | None = None
    wind: Wind = Field(default_factory=Wind)
    materials: Materials = Field(default_factory=Materials)
    step_deg: float = Field(45.0, ge=5.0, le=90.0)

    @model_validator(mode="after")
    def single_geometry(self):
        if (self.building is None) == (self.mesh is None):
            raise ValueError("Provide exactly one of building or mesh")
        return self


class ReportRequest(Inputs):
    simulation: Simulation
    format: Literal["json", "markdown", "csv"] = "json"


def _resolve_geometry(building: Building | None, mesh_upload: Upload | None):
    if mesh_upload is not None:
        try:
            mesh, b = load_mesh(mesh_upload)
            return mesh, b, True
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
    assert building is not None
    return generate_mesh(building), building, False


def _run_simulation(request: Simulation, persist: bool) -> dict:
    if persist and request.mesh is not None:
        raise HTTPException(422, "History accepts parametric designs only. Export a report for uploaded meshes.")
    mesh, b, imported = _resolve_geometry(request.building, request.mesh)
    wind = solve_wind(mesh, b, request.wind, request.materials.glass, imported)
    surge = solve_surge(mesh, b, request.surge, wind_angle_deg=request.wind.angle_deg)
    risk = evaluate(
        wind,
        surge,
        request.materials,
        request.surge.shear_capacity_kn,
        request.surge.moment_capacity_kn_m,
        building=b,
    )
    if imported:
        risk["warnings"].append("Imported loads use bounding dimensions and unmitigated reference coefficients.")
    payload = {"wind": wind, "surge": surge, "risk": risk}
    if persist:
        meta = SIMULATION_STORE.save(request.model_dump(exclude={"mesh"}), payload, label=request.label)
        payload["simulation_id"] = meta["simulation_id"]
        payload["created_at"] = meta["created_at"]
    return payload


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/api/v1/meta")
def meta():
    return {
        "history_enabled": True,
        "max_compare_candidates": 10,
        "api_version": API_VERSION,
        "standards": ["IS 875 (Part 3):2015", "ASCE 7-22", "FEMA P-55"],
        "solvers": {
            "wind_flow": "jacobi_pcg_3d_48x32x32",
            "wind_envelope": "360_degree_directional_cp_and_moment_integration",
            "storm_surge": "ssp_rk2_rusanov_kurganov_petrova_40x30",
        },
        "endpoints": [
            "GET /health",
            "GET /api/v1/meta",
            "POST /simulate",
            "POST /api/v1/simulate",
            "POST /api/v1/wind/sweep",
            "GET /api/v1/simulations",
            "GET /api/v1/simulations/{simulation_id}",
            "DELETE /api/v1/simulations/{simulation_id}",
            "GET /api/v1/materials",
            "GET /api/v1/materials/{category}/{material_id}",
            "POST /api/v1/materials",
            "POST /api/v1/compare",
            "GET /api/v1/reports/{simulation_id}",
            "POST /api/v1/reports",
        ],
    }


@app.post("/simulate")
def simulate(request: Simulation):
    return _run_simulation(request, persist=request.save_history)


@app.post("/api/v1/simulate")
def simulate_v1(request: Simulation):
    # The v1 history endpoint defaults to persistence for reproducible parametric requests.
    persist = request.mesh is None if "save_history" not in request.model_fields_set else request.save_history
    return _run_simulation(request, persist=persist)


@app.post("/api/v1/wind/sweep")
def wind_sweep(request: WindSweepRequest):
    mesh, b, imported = _resolve_geometry(request.building, request.mesh)
    return sweep_wind_360(
        mesh,
        b,
        request.wind,
        request.materials.glass,
        step_deg=request.step_deg,
        imported=imported,
    )


@app.get("/api/v1/simulations")
def list_simulations(
    terrain: Literal["open", "coastal", "urban"] | None = None,
    breached: bool | None = None,
    min_score: float | None = Query(None, ge=0, le=100),
    max_score: float | None = Query(None, ge=0, le=100),
    label: str | None = None,
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
):
    return SIMULATION_STORE.list(
        terrain=terrain,
        breached=breached,
        min_score=min_score,
        max_score=max_score,
        label=label,
        limit=limit,
        offset=offset,
    )


@app.get("/api/v1/simulations/{simulation_id}")
def get_simulation(simulation_id: str):
    record = SIMULATION_STORE.get(simulation_id)
    if record is None:
        raise HTTPException(404, f"Simulation '{simulation_id}' not found")
    return record


@app.delete("/api/v1/simulations/{simulation_id}")
def delete_simulation(simulation_id: str):
    if not SIMULATION_STORE.delete(simulation_id):
        raise HTTPException(404, f"Simulation '{simulation_id}' not found")
    return {"deleted": True, "simulation_id": simulation_id}


@app.get("/api/v1/materials")
def list_materials(category: MaterialCategory | None = None):
    return MATERIALS_DB.list_all(category=category)


@app.get("/api/v1/materials/{category}/{material_id}")
def get_material(category: MaterialCategory, material_id: str):
    try:
        return {"category": category, "material_id": material_id, **MATERIALS_DB.get(category, material_id)}
    except KeyError as exc:
        raise HTTPException(404, str(exc)) from exc


@app.post("/api/v1/materials", status_code=201)
def register_material(item: CustomMaterialRequest):
    return MATERIALS_DB.register(item)


@app.post("/api/v1/compare")
def compare(request: CompareRequest):
    try:
        return compare_designs(request, store=SIMULATION_STORE)
    except KeyError as exc:
        raise HTTPException(404, str(exc)) from exc


@app.get("/api/v1/reports/{simulation_id}")
def get_report(
    simulation_id: str,
    format: Literal["json", "markdown", "csv"] = "json",
):
    record = SIMULATION_STORE.get(simulation_id)
    if record is None:
        raise HTTPException(404, f"Simulation '{simulation_id}' not found")
    report = build_json_report(
        record["request"],
        record["result"],
        simulation_id=record["simulation_id"],
        label=record["label"],
        created_at=record["created_at"],
    )
    if format == "markdown":
        return PlainTextResponse(build_markdown_report(report), media_type="text/markdown")
    if format == "csv":
        return PlainTextResponse(build_csv_report(report), media_type="text/csv")
    return report


@app.post("/api/v1/reports")
def generate_report(request: ReportRequest):
    result = _run_simulation(request.simulation, persist=request.simulation.save_history)
    report = build_json_report(
        request.simulation.model_dump(),
        result,
        simulation_id=result.get("simulation_id"),
        label=request.simulation.label,
        created_at=result.get("created_at"),
    )
    if request.format == "markdown":
        return PlainTextResponse(build_markdown_report(report), media_type="text/markdown")
    if request.format == "csv":
        return PlainTextResponse(build_csv_report(report), media_type="text/csv")
    return report
