"""Stateless public API. Only explicitly registered operations are reachable."""
import anyio
from anyio import to_process
from fastapi import FastAPI, HTTPException

from . import main
from .limits import BodyLimit

app = FastAPI(title="Galeform educational demo", version=main.API_VERSION,
              docs_url=None, redoc_url=None, openapi_url=None)
app.add_middleware(BodyLimit)
app.get("/health")(main.health)
app.get("/api/v1/materials")(main.list_materials)
app.get("/api/v1/materials/{category}/{material_id}")(main.get_material)

# Single ASGI worker per container. Reject excess work rather than queueing it.
SLOTS = anyio.CapacityLimiter(2)
DEADLINE_SECONDS = 15
MAX_COMPARE_CANDIDATES = 4


def _execute(operation, request):
    try:
        return operation(request)
    except HTTPException as exc:
        # HTTPException cannot reliably be pickled across worker boundaries.
        from fastapi.responses import JSONResponse
        return JSONResponse({"detail": exc.detail}, status_code=exc.status_code)


async def _bounded(operation, request):
    try:
        SLOTS.acquire_nowait()
    except anyio.WouldBlock:
        raise HTTPException(503, "Solver busy. Retry shortly.", headers={"Retry-After": "2"})
    try:
        with anyio.fail_after(DEADLINE_SECONDS):
            return await to_process.run_sync(_execute, operation, request, cancellable=True)
    except TimeoutError:
        raise HTTPException(504, "Solver time limit exceeded")
    finally:
        SLOTS.release()


@app.get("/api/v1/meta")
def meta():
    return {**main.meta(), "history_enabled": False,
            "max_compare_candidates": MAX_COMPARE_CANDIDATES,
            "endpoints": sorted(f"{method} {route.path}" for route in app.routes
                                for method in route.methods)}


def _stateless(request):
    if request.save_history:
        raise HTTPException(422, "History is disabled in the public demo")


@app.post("/simulate")
@app.post("/api/v1/simulate")
async def simulate(request: main.Simulation):
    _stateless(request)
    return await _bounded(main.simulate, request)


@app.post("/api/v1/wind/sweep")
async def sweep(request: main.WindSweepRequest):
    if request.step_deg < 15 or request.mesh is not None:
        raise HTTPException(422, "Demo sweeps require a parametric design and a step of at least 15 degrees")
    return await _bounded(main.wind_sweep, request)


@app.post("/api/v1/compare")
async def compare(request: main.CompareRequest):
    if not request.candidates or len(request.candidates) > MAX_COMPARE_CANDIDATES or request.sweep_step_deg < 45:
        raise HTTPException(422, "Demo supports 2–4 inline designs and sweep steps of at least 45 degrees")
    return await _bounded(main.compare, request)


@app.post("/api/v1/reports")
async def report(request: main.ReportRequest):
    _stateless(request.simulation)
    return await _bounded(main.generate_report, request)
