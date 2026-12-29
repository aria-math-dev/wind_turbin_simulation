from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import Field, model_validator

from .geometry import Building, Inputs, Upload, generate_mesh, load_mesh
from .risk_engine import Materials, evaluate
from .surge_solver import Surge, solve_surge
from .wind_solver import Wind, solve_wind

app = FastAPI(title="Wind and surge screening")
app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:3000"],
                   allow_methods=["GET", "POST"], allow_headers=["Content-Type"])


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


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/simulate")
def simulate(request: Simulation):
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
    risk = evaluate(wind, surge, request.materials, request.surge.shear_capacity_kn)
    if request.mesh:
        risk["warnings"].append("Imported loads use bounding dimensions and unmitigated reference coefficients.")
    return {"wind": wind, "surge": surge, "risk": risk}
