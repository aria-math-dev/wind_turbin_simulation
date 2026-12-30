// Saturate at the same pressure in every run. Exact zone peaks remain in reports.
export const PRESSURE_LIMIT_KPA = 5;
export const terrains = ["open", "coastal", "urban"] as const;
export type Terrain = typeof terrains[number];

export const roofTypes = ["flat", "flat_parapet", "gable", "hip"] as const;
export type RoofType = typeof roofTypes[number];

export const stiltShapes = ["square", "circular"] as const;
export type StiltShape = typeof stiltShapes[number];

export const windStandards = ["is875", "asce7"] as const;
export type WindStandard = typeof windStandards[number];

export type Design = {
  width: number;
  depth: number;
  height: number;
  corner_chamfer: number;
  taper_ratio: number;
  roof_pitch: number;
  roof_type: RoofType;
  stilt_height: number;
  stilt_shape: StiltShape;
  stilt_count: number;
  dead_load_kpa: number | null;
};

export type Hazard = {
  speed: number;
  angle: number;
  surgeAngle: number | null;
  terrain: Terrain;
  depth: number;
  froude: number;
  standard: WindStandard;
  include_breaking_wave: boolean;
  include_debris: boolean;
  moment_capacity_kn_m: number | null;
};

export type MaterialsSelection = {
  glass: string;
  roof: string;
};

export type MeshUpload = {
  name: string;
  format: "stl" | "obj";
  data_base64: string;
  sizeBytes: number;
};

export const presets = [
  { label: "Tropical Storm", speed: 110, depth: 1.0, terrain: "coastal" as Terrain },
  { label: "Super Cyclone", speed: 280, depth: 3.0, terrain: "coastal" as Terrain },
  { label: "Coastal Surge", speed: 85, depth: 4.0, terrain: "coastal" as Terrain },
] as const;

export const initialDesign: Design = {
  width: 20,
  depth: 16,
  height: 12,
  corner_chamfer: 1.0,
  taper_ratio: 0.1,
  roof_pitch: 8,
  roof_type: "gable",
  stilt_height: 2.0,
  stilt_shape: "square",
  stilt_count: 4,
  dead_load_kpa: null,
};

export const initialHazard: Hazard = {
  speed: 110,
  depth: 1.0,
  terrain: "coastal",
  angle: 0,
  surgeAngle: null,
  froude: 0.7,
  standard: "is875",
  include_breaking_wave: false,
  include_debris: false,
  moment_capacity_kn_m: null,
};

export const initialMaterials: MaterialsSelection = {
  glass: "tempered_curtain_wall_8_10mm",
  roof: "standing_seam_cyclone_clips",
};

export const fallbackGlassMaterials: Record<string, MaterialEntry> = {
  annealed_6mm: { name: "Annealed Single-Pane (6 mm)", onset_kpa: 1.5, ultimate_kpa: 2.2 },
  tempered_curtain_wall_8_10mm: { name: "Tempered Curtain Wall (8-10 mm)", onset_kpa: 2.5, ultimate_kpa: 3.8 },
  cyclone_laminated_igu_12mm_plus: { name: "Cyclone Laminated IGU (>=12 mm)", onset_kpa: 4.0, ultimate_kpa: 6.0 },
};

export const fallbackRoofMaterials: Record<string, MaterialEntry> = {
  corrugated_metal_standard_screws: { name: "Corrugated Metal (Std Screws)", onset_kpa: 1.2, ultimate_kpa: 2.0 },
  standing_seam_cyclone_clips: { name: "Standing-Seam (Cyclone Clips)", onset_kpa: 2.5, ultimate_kpa: 3.8 },
  tiles_unclipped: { name: "Roof Tiles (Unclipped)", onset_kpa: 1.0, ultimate_kpa: 1.4 },
  tiles_mechanically_fastened: { name: "Roof Tiles (Fastened)", onset_kpa: 2.2, ultimate_kpa: 2.8 },
  rcc_slab_cast_in_situ: { name: "Cast-in-Situ RCC Slab (150 mm)", onset_kpa: 6.5, ultimate_kpa: 9.5 },
};

export type MaterialEntry = {
  name?: string;
  onset_kpa?: number;
  ultimate_kpa?: number;
  triggers_internal_breach?: boolean;
  dead_load_kpa?: number;
  cost_per_m2_usd?: number;
  code_ref?: string;
  recommended_for?: string;
  custom?: boolean;
};

export type MaterialsCatalog = {
  schema_version: string;
  glass_facades: Record<string, MaterialEntry>;
  roof_panels: Record<string, MaterialEntry>;
  structural_systems: Record<string, Record<string, unknown>>;
};

export function clampChamfer(design: Design): number {
  const maxChamfer = Math.max(0, Math.min(design.width, design.depth) / 2 - 0.1);
  return Math.min(design.corner_chamfer, maxChamfer);
}

export type RequestBody = {
  building?: {
    width: number;
    depth: number;
    height: number;
    corner_chamfer: number;
    taper_ratio: number;
    roof_pitch: number;
    roof_type: RoofType;
    stilt_height: number;
    stilt_shape: StiltShape;
    stilt_count: number;
    dead_load_kpa: number | null;
  };
  mesh?: {
    format: "stl" | "obj";
    data_base64: string;
  };
  wind: {
    speed_m_s: number;
    terrain: Terrain;
    angle_deg: number;
    standard: WindStandard;
  };
  surge: {
    depth_m: number;
    angle_deg: number | null;
    froude: number;
    shear_capacity_kn: number | null;
    moment_capacity_kn_m: number | null;
    include_breaking_wave: boolean;
    include_debris: boolean;
  };
  materials: MaterialsSelection;
  label?: string;
  save_history?: boolean;
};

export function requestFor(
  design: Design,
  hazard: Hazard,
  capacity: number | null,
  materials: MaterialsSelection = initialMaterials,
  upload: MeshUpload | null = null,
): RequestBody {
  const base: RequestBody = {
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
    materials,
  };
  if (upload) {
    base.mesh = { format: upload.format, data_base64: upload.data_base64 };
  } else {
    base.building = {
      width: design.width,
      depth: design.depth,
      height: design.height,
      corner_chamfer: clampChamfer(design),
      taper_ratio: design.taper_ratio,
      roof_pitch: design.roof_type === "flat" || design.roof_type === "flat_parapet" ? 0 : design.roof_pitch,
      roof_type: design.roof_type,
      stilt_height: design.stilt_height,
      stilt_shape: design.stilt_shape,
      stilt_count: design.stilt_count,
      dead_load_kpa: design.dead_load_kpa,
    };
  }
  return base;
}

export type Surface = {
  zone: string;
  cp: number;
  pressure_kpa: number;
  point_m: [number, number, number];
};

export type Failure = {
  severity: "ultimate" | "onset";
  utilization: number;
  zone: string;
  point_m?: [number, number, number];
  cp?: number;
  pressure_kpa?: number;
  ultimate_kpa?: number;
  base_shear_kn?: number;
  capacity_kn?: number;
  overturning_moment_kn_m?: number;
  capacity_kn_m?: number;
};

export type Vector = [number, number, number, number, number, number];

export type WindDiagnostics = {
  method: string;
  iterations: number;
  initial_residual: number;
  final_residual: number;
  relative_residual: number;
  max_divergence_1_s: number;
  converged: boolean;
};

export type SurgeDiagnostics = {
  method: string;
  steps: number;
  min_dt_s: number;
  max_froude_local: number;
  mass_ratio: number;
  initial_volume_m3: number;
  final_volume_m3: number;
  net_boundary_inflow_m3: number;
  mass_balance_error: number;
  stable: boolean;
};

export type StructuralSummary = {
  wind_base_shear_kn: number;
  surge_base_shear_kn: number;
  combined_base_shear_kn: number;
  wind_overturning_moment_kn_m: number;
  surge_overturning_moment_kn_m: number;
  combined_overturning_moment_kn_m: number;
  restoring_moment_kn_m: number | null;
  overturning_safety_factor: number | null;
  combined_uplift_and_buoyancy_kn: number;
};

export type Result = {
  simulation_id?: string;
  created_at?: string;
  wind: {
    angle_deg?: number;
    standard?: WindStandard;
    global_load_model?: string;
    surfaces: Surface[];
    vectors: Vector[];
    grid_shape: number[];
    breached: boolean;
    peak_suction_kpa?: number;
    peak_pressure_kpa?: number;
    drag_force_kn?: number;
    crosswind_force_kn?: number;
    uplift_force_kn?: number;
    base_shear_kn?: number;
    overturning_moment_kn_m?: number;
    torsional_moment_kn_m?: number;
    moment_lever_arm_m?: number;
    force_vector_kn?: [number, number, number];
    moment_vector_kn_m?: [number, number, number];
    solver_diagnostics?: WindDiagnostics;
  };
  surge: {
    angle_deg?: number;
    hydrodynamic_base_shear_kn: number;
    hydrodynamic_legs_kn?: number;
    hydrodynamic_wall_kn?: number;
    hydrostatic_kn: number;
    breaking_wave_kn?: number;
    debris_impact_kn?: number;
    buoyancy_kn?: number;
    base_shear_kn: number;
    total_extreme_base_shear_kn?: number;
    overturning_moment_kn_m?: number;
    moment_lever_arm_m?: number;
    force_vector_kn?: [number, number, number];
    moment_vector_kn_m?: [number, number, number];
    approach_speed_m_s: number;
    projected_width_m?: number;
    projected_depth_m?: number;
    grid: {
      x_m: number[];
      y_m: number[];
      angle_deg?: number;
      elapsed_s: number;
      depth_m: number[][];
      max_depth_m: number;
      solver_diagnostics?: SurgeDiagnostics;
    };
  };
  risk: {
    resilience_score: number;
    risk_rating?: "low" | "moderate" | "high" | "critical";
    critical_zones: Failure[];
    surge_assessed: boolean;
    moment_assessed?: boolean;
    warnings: string[];
    recommendations?: string[];
    structural_summary?: StructuralSummary;
  };
};

export type SweepDirection = {
  angle_deg: number;
  peak_suction_kpa: number;
  roof_suction_kpa: number;
  peak_pressure_kpa: number;
  drag_force_kn: number;
  uplift_force_kn: number;
  base_shear_kn: number;
  overturning_moment_kn_m: number;
  breached: boolean;
};

export type WindSweepResult = {
  step_deg: number;
  count: number;
  critical_angle_suction_deg: number;
  critical_angle_shear_deg: number;
  critical_angle_moment_deg: number;
  max_suction_kpa: number;
  max_base_shear_kn: number;
  max_overturning_moment_kn_m: number;
  any_breach: boolean;
  directions: SweepDirection[];
};

export type ComparisonRanking = {
  name: string;
  simulation_id?: string;
  rank: number;
  resilience_score: number;
  risk_rating: string;
  breached: boolean;
  peak_suction_kpa: number;
  wind_base_shear_kn: number;
  surge_base_shear_kn: number;
  combined_base_shear_kn: number;
  wind_overturning_moment_kn_m: number;
  surge_overturning_moment_kn_m: number;
  combined_overturning_moment_kn_m: number;
  critical_zone_count: number;
  estimated_envelope_cost_usd: number | null;
  sweep_max_suction_kpa: number | null;
  sweep_critical_angle_deg: number | null;
  recommendations: string[];
  deltas_vs_baseline: {
    resilience_score_pts: number;
    peak_suction_pct: number;
    combined_base_shear_pct: number;
    combined_moment_pct: number;
    cost_delta_usd: number | null;
  };
};

export type CompareResult = {
  baseline: string;
  recommended: string;
  hazard: {
    wind_speed_m_s: number;
    wind_angle_deg: number;
    terrain: Terrain;
    standard: WindStandard;
    surge_depth_m: number;
    surge_froude: number;
  };
  rankings: ComparisonRanking[];
};

export type SimulationSummary = {
  simulation_id: string;
  created_at: string;
  label: string | null;
  terrain: Terrain;
  wind_speed_m_s: number;
  wind_angle_deg: number;
  surge_depth_m: number;
  resilience_score: number;
  risk_rating: string;
  breached: boolean;
  peak_suction_kpa: number;
  wind_base_shear_kn: number;
  surge_base_shear_kn: number;
  combined_moment_kn_m: number;
};

export type SavedSimulationRecord = {
  simulation_id: string;
  created_at: string;
  label: string | null;
  summary: Omit<SimulationSummary, "simulation_id" | "created_at" | "label">;
  request: RequestBody;
  result: Result;
};

export function metrics(result: Result) {
  const roof = result.wind.surfaces.filter((p) => p.zone.startsWith("roof"));
  const uplift = Math.max(0, ...roof.map((p) => -p.pressure_kpa));
  const summary = result.risk.structural_summary;
  const surgeMoment = result.surge.overturning_moment_kn_m ?? summary?.surge_overturning_moment_kn_m ?? 0;
  const windMoment = result.wind.overturning_moment_kn_m ?? summary?.wind_overturning_moment_kn_m ?? 0;
  const combinedMoment = summary?.combined_overturning_moment_kn_m ?? Math.max(windMoment, surgeMoment);
  const combinedShear = summary?.combined_base_shear_kn ?? (result.wind.base_shear_kn ?? 0) + result.surge.base_shear_kn;
  return {
    roof_uplift_kpa: uplift,
    wind_moment_kn_m: windMoment,
    surge_moment_kn_m: surgeMoment,
    combined_moment_kn_m: combinedMoment,
    combined_base_shear_kn: combinedShear,
  };
}

export const fmt = (value: number, digits = 1) =>
  Number.isFinite(value)
    ? value.toLocaleString("en-US", { minimumFractionDigits: digits, maximumFractionDigits: digits })
    : "—";

export const fmtSigned = (value: number, digits = 1) =>
  Number.isFinite(value) ? (value > 0 ? "+" : "") + fmt(value, digits) : "—";
