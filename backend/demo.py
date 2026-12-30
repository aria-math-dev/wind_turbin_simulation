"""Public demonstration API: stateless simulations only."""
from fastapi import FastAPI
from .main import Simulation, _run_simulation

app = FastAPI(title="Galeform demonstration API", docs_url=None, redoc_url=None, openapi_url=None)

@app.get("/health")
def health():
    return {"status": "ok"}

@app.post("/simulate")
def simulate(request: Simulation):
    return _run_simulation(request, persist=False)
