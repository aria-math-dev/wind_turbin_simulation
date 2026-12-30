export const terrains = ["open", "coastal", "urban"] as const;
export type Terrain = typeof terrains[number];
export type Design = { corner_chamfer: number; taper_ratio: number; roof_pitch: number; stilt_height: number };
export type Hazard = { speed: number; angle: number; terrain: Terrain; depth: number };
export const presets = [
  { label: "Tropical Storm", speed: 110, depth: 1, terrain: "coastal" },
  { label: "Super Cyclone", speed: 280, depth: 3, terrain: "coastal" },
  { label: "Coastal Surge", speed: 85, depth: 4, terrain: "coastal" },
] as const;
export const initialDesign: Design = { corner_chamfer: 1, taper_ratio: 0.1, roof_pitch: 8, stilt_height: 2 };
export const initialHazard: Hazard = { speed: 110, depth: 1, terrain: "coastal", angle: 0 };
export const dimensions = { width: 20, depth: 16, height: 12 };
export const materials = { glass: "tempered_curtain_wall_8_10mm", roof: "standing_seam_cyclone_clips" };

export function requestFor(design: Design, { speed, terrain, depth }: Hazard, capacity: number | null) {
  return {
    building: { ...dimensions, ...design },
    wind: { speed_m_s: speed / 3.6, terrain },
    surge: { depth_m: depth, froude: 0.7, shear_capacity_kn: capacity },
    materials,
  };
}
export type RequestBody = ReturnType<typeof requestFor>;
export type Surface = {
  zone: string; cp: number; pressure_kpa: number; point_m: [number, number, number];
};
type Failure = { severity: "ultimate" | "onset"; utilization: number } &
  ((Surface & { ultimate_kpa: number }) | { zone: "base"; base_shear_kn: number; capacity_kn: number });
export type Vector = [number, number, number, number, number, number];
export type Result = {
  wind: { surfaces: Surface[]; vectors: Vector[]; grid_shape: number[]; breached: boolean };
  surge: {
    hydrodynamic_base_shear_kn: number; hydrostatic_kn: number; base_shear_kn: number;
    approach_speed_m_s: number;
    grid: { x_m: number[]; y_m: number[]; elapsed_s: number; depth_m: number[][]; max_depth_m: number };
  };
  risk: { resilience_score: number; critical_zones: Failure[]; surge_assessed: boolean; warnings: string[] };
};

export function metrics(input: RequestBody, result: Result) {
  const roof = result.wind.surfaces.filter(p => p.zone.startsWith("roof"));
  const uplift = Math.max(0, ...roof.map(p => -p.pressure_kpa));
  const { building: b, surge: { depth_m: depth } } = input;
  const legs = Math.min(depth, b.stilt_height), wall = depth - legs;
  // Equal drag coefficients for square supports and wall in the supplied model.
  const columns = 4 * Math.min(0.5, 0.08 * Math.min(b.width, b.depth)) * legs;
  const face = b.width * wall;
  const arm = (columns * legs / 2 + face * (legs + wall / 2)) / (columns + face || 1);
  const moment = result.surge.hydrodynamic_base_shear_kn * arm +
    result.surge.hydrostatic_kn * (legs + wall / 3);
  return { roof_uplift_kpa: uplift, estimated_surge_moment_kn_m: moment };
}
export const fmt = (value: number, digits = 1) =>
  value.toLocaleString("en-US", { minimumFractionDigits: digits, maximumFractionDigits: digits });
