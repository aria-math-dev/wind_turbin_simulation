import type {
  CompareResult,
  Design,
  Hazard,
  MaterialsCatalog,
  MaterialsSelection,
  RequestBody,
  Result,
  SavedSimulationRecord,
  SimulationSummary,
  WindSweepResult,
} from "./model";

function request(url: string, options?: RequestInit) {
  return fetch(url, { ...options, signal: AbortSignal.timeout(20000) });
}

export type ApiCapabilities = {
  historyEnabled: boolean;
  maxCompareCandidates: number;
};

export async function fetchCapabilities(): Promise<ApiCapabilities> {
  const response = await request("/api/v1/meta");
  if (!response.ok) return { historyEnabled: false, maxCompareCandidates: 4 };
  const meta = await response.json();
  const canSave = meta.history_enabled === true;
  const rawMax = meta.max_compare_candidates;
  const maxCompareCandidates =
    typeof rawMax === "number" && Number.isFinite(rawMax)
      ? Math.max(2, Math.min(10, Math.floor(rawMax)))
      : canSave
        ? 10
        : 4;
  return { historyEnabled: canSave, maxCompareCandidates };
}

export async function historyEnabled(): Promise<boolean> {
  return (await fetchCapabilities()).historyEnabled;
}

export async function fetchMaterials(): Promise<MaterialsCatalog> {
  const res = await request("/api/v1/materials");
  if (!res.ok) throw new Error("Failed to load materials catalog");
  return res.json();
}

export async function saveSimulation(input: RequestBody, label: string): Promise<Result> {
  const res = await request("/api/v1/simulate", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ ...input, label, save_history: true }),
  });
  if (!res.ok) throw new Error("Failed to save simulation");
  return res.json();
}

export async function listSimulations(params?: {
  terrain?: string;
  breached?: boolean;
  limit?: number;
}): Promise<{ total: number; items: SimulationSummary[] }> {
  const qs = new URLSearchParams();
  if (params?.terrain) qs.set("terrain", params.terrain);
  if (params?.breached !== undefined) qs.set("breached", String(params.breached));
  if (params?.limit) qs.set("limit", String(params.limit));
  const res = await request("/api/v1/simulations" + (qs.size ? "?" + qs.toString() : ""));
  if (!res.ok) throw new Error("Failed to load simulation history");
  return res.json();
}

export async function getSimulation(id: string): Promise<SavedSimulationRecord> {
  const res = await request("/api/v1/simulations/" + encodeURIComponent(id));
  if (!res.ok) throw new Error("Simulation not found");
  return res.json();
}

export async function deleteSimulation(id: string): Promise<void> {
  const res = await request("/api/v1/simulations/" + encodeURIComponent(id), { method: "DELETE" });
  if (!res.ok) throw new Error("Failed to delete simulation");
}

export type CandidateInput = {
  name: string;
  building: {
    width: number;
    depth: number;
    height: number;
    corner_chamfer: number;
    taper_ratio: number;
    roof_pitch: number;
    roof_type: Design["roof_type"];
    stilt_height: number;
    stilt_shape: Design["stilt_shape"];
    stilt_count: number;
    dead_load_kpa: number | null;
  };
  materials: MaterialsSelection;
};

export async function compareCandidates(
  candidates: CandidateInput[],
  hazard: Hazard,
  capacity: number | null,
  include360Sweep = false,
): Promise<CompareResult> {
  const res = await request("/api/v1/compare", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      candidates,
      wind: {
        speed_m_s: hazard.speed / 3.6,
        terrain: hazard.terrain,
        angle_deg: hazard.angle,
        standard: hazard.standard,
      },
      surge: {
        depth_m: hazard.depth,
        angle_deg: hazard.surgeAngle,
        froude: hazard.froude,
        shear_capacity_kn: capacity,
        moment_capacity_kn_m: hazard.moment_capacity_kn_m,
        include_breaking_wave: hazard.include_breaking_wave,
        include_debris: hazard.include_debris,
      },
      include_360_sweep: include360Sweep,
      sweep_step_deg: 45,
    }),
  });
  if (!res.ok) throw new Error("Failed to compare designs");
  return res.json();
}

export async function compareSavedSimulations(simulationIds: string[]): Promise<CompareResult> {
  const res = await request("/api/v1/compare", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ simulation_ids: simulationIds }),
  });
  if (!res.ok) throw new Error("Failed to compare saved simulations");
  return res.json();
}

export async function runWindSweep(input: RequestBody, stepDeg = 30): Promise<WindSweepResult> {
  const payload = input.mesh
    ? { mesh: input.mesh, wind: input.wind, materials: input.materials, step_deg: stepDeg }
    : { building: input.building, wind: input.wind, materials: input.materials, step_deg: stepDeg };
  const res = await request("/api/v1/wind/sweep", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (!res.ok) throw new Error("Failed to run 360-degree wind sweep");
  return res.json();
}

export async function fetchBackendReport(
  input: RequestBody,
  format: "json" | "markdown" | "csv",
): Promise<string> {
  const res = await request("/api/v1/reports", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ simulation: input, format }),
  });
  if (!res.ok) throw new Error("Failed to generate report");
  return format === "json" ? JSON.stringify(await res.json(), null, 2) : res.text();
}
