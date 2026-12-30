"use client";

import { useEffect, useState } from "react";
import { Award, Compass, Play, RefreshCw, AlertCircle } from "lucide-react";
import { compareCandidates, runWindSweep, type CandidateInput } from "@/lib/api";
import {
  clampChamfer,
  fmt,
  fmtSigned,
  type CompareResult,
  type Design,
  type Hazard,
  type MaterialsSelection,
  type RequestBody,
  type WindSweepResult,
} from "@/lib/model";

type Props = {
  design: Design;
  hazard: Hazard;
  materials: MaterialsSelection;
  capacity: number | null;
  input: RequestBody;
  onSelectAngle?: (angle: number) => void;
};

function PolarSweepChart({
  sweep,
  metric,
  onSelectAngle,
}: {
  sweep: WindSweepResult;
  metric: "base_shear_kn" | "overturning_moment_kn_m" | "peak_suction_kpa";
  onSelectAngle?: (angle: number) => void;
}) {
  const size = 280;
  const cx = size / 2;
  const cy = size / 2;
  const rMax = 104;
  const values = sweep.directions.map((d) => d[metric]);
  const maxVal = Math.max(1e-3, ...values);

  const pts = sweep.directions.map((d) => {
    const rad = (d.angle_deg * Math.PI) / 180;
    const r = (d[metric] / maxVal) * rMax;
    return {
      x: cx + Math.cos(rad) * r,
      y: cy - Math.sin(rad) * r,
      d,
    };
  });
  const poly = pts.map((p) => `${p.x.toFixed(1)},${p.y.toFixed(1)}`).join(" ");

  return (
    <svg viewBox={`0 0 ${size} ${size}`} className="polar-svg" role="img" aria-label="360-degree wind polar plot">
      {[0.25, 0.5, 0.75, 1].map((f) => (
        <circle key={f} cx={cx} cy={cy} r={rMax * f} fill="none" stroke="#24364a" strokeDasharray={f < 1 ? "3 3" : undefined} />
      ))}
      {[0, 45, 90, 135, 180, 225, 270, 315].map((deg) => {
        const rad = (deg * Math.PI) / 180;
        const x2 = cx + Math.cos(rad) * rMax;
        const y2 = cy - Math.sin(rad) * rMax;
        const lx = cx + Math.cos(rad) * (rMax + 18);
        const ly = cy - Math.sin(rad) * (rMax + 18);
        return (
          <g key={deg}>
            <line x1={cx} y1={cy} x2={x2} y2={y2} stroke="#1f3145" />
            <text x={lx} y={ly + 4} textAnchor="middle" fill="#8ca3ba" fontSize="10">
              {deg}°
            </text>
          </g>
        );
      })}
      <polygon points={poly} fill="#56e1c133" stroke="#56e1c1" strokeWidth="2" />
      {pts.map(({ x, y, d }) => (
        <circle
          key={d.angle_deg}
          cx={x}
          cy={y}
          r={d.breached ? 5.5 : 4}
          fill={d.breached ? "#ff5c72" : "#56e1c1"}
          stroke="#0a111c"
          strokeWidth="1.5"
          style={{ cursor: onSelectAngle ? "pointer" : "default" }}
          onClick={() => onSelectAngle?.(d.angle_deg)}
        >
          <title>{`${d.angle_deg}°: ${fmt(d[metric], 2)}${d.breached ? " (Breach)" : ""}`}</title>
        </circle>
      ))}
    </svg>
  );
}

export default function CompareDashboard({
  design,
  hazard,
  materials,
  capacity,
  input,
  onSelectAngle,
}: Props) {
  const [comparison, setComparison] = useState<CompareResult | null>(null);
  const [sweep, setSweep] = useState<WindSweepResult | null>(null);
  const [sweepMetric, setSweepMetric] = useState<
    "base_shear_kn" | "overturning_moment_kn_m" | "peak_suction_kpa"
  >("overturning_moment_kn_m");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  async function runComparison() {
    setLoading(true);
    setError("");
    try {
      const baseB = {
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
      const optChamfer = Math.min(Math.min(design.width, design.depth) * 0.12, Math.min(design.width, design.depth) / 2 - 0.1);
      const candidates: CandidateInput[] = [
        {
          name: "Current Design",
          building: baseB,
          materials,
        },
        {
          name: "Unmitigated Box",
          building: {
            ...baseB,
            corner_chamfer: 0,
            taper_ratio: 0,
            roof_type: "flat",
            roof_pitch: 0,
            stilt_height: 0,
            stilt_shape: "square",
          },
          materials: { glass: "annealed_6mm", roof: "corrugated_metal_standard_screws" },
        },
        {
          name: "Aerodynamic Taper",
          building: {
            ...baseB,
            corner_chamfer: optChamfer,
            taper_ratio: 0.25,
            roof_type: "gable",
            roof_pitch: 30,
          },
          materials,
        },
        {
          name: "Cyclone Hardened",
          building: {
            ...baseB,
            corner_chamfer: optChamfer,
            taper_ratio: 0.25,
            roof_type: "hip",
            roof_pitch: 30,
            stilt_height: Math.max(design.stilt_height, hazard.depth + 0.5),
            stilt_shape: "circular",
          },
          materials: {
            glass: "cyclone_laminated_igu_12mm_plus",
            roof: "rcc_slab_cast_in_situ",
          },
        },
      ];
      const [compRes, sweepRes] = await Promise.all([
        compareCandidates(candidates, hazard, capacity, true),
        runWindSweep(input, 30),
      ]);
      setComparison(compRes);
      setSweep(sweepRes);
    } catch {
      setError("Comparison API unavailable. Verify Neon backend is running on port 8000.");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    void runComparison();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const maxMoment = comparison
    ? Math.max(1, ...comparison.rankings.map((r) => r.combined_overturning_moment_kn_m))
    : 1;
  const maxShear = comparison
    ? Math.max(1, ...comparison.rankings.map((r) => r.combined_base_shear_kn))
    : 1;

  return (
    <section className="dashboard-wrap">
      <div className="dashboard-head">
        <div>
          <h2>Design Comparison &amp; 360° Wind Polar Envelope</h2>
          <p className="hint">
            Evaluated live against {fmt(hazard.speed, 0)} km/h ({hazard.terrain}) ·{" "}
            {fmt(hazard.depth, 1)} m surge · {hazard.standard.toUpperCase()}
          </p>
        </div>
        <button className="primary" disabled={loading} onClick={() => void runComparison()}>
          {loading ? <RefreshCw size={15} className="animate-spin" /> : <Play size={15} />}
          {loading ? "Evaluating…" : "Re-run comparison"}
        </button>
      </div>

      {error && (
        <div className="panel p-4 mb-4 flex items-center gap-2 text-amber-200">
          <AlertCircle size={17} />
          <span>{error}</span>
        </div>
      )}

      <div className="compare-grid">
        <div className="panel p-5">
          <div className="flex items-center justify-between mb-4 gap-2 flex-wrap">
            <h3 className="m-0">Ranked Archetypes (POST /api/v1/compare)</h3>
            {comparison && (
              <span className="badge-win">
                <Award size={14} /> Recommended: {comparison.recommended}
              </span>
            )}
          </div>

          {!comparison && loading && <p className="hint">Computing comparison rankings…</p>}
          {comparison && (
            <div className="compare-table-wrap">
              <table className="compare-table">
                <thead>
                  <tr>
                    <th>Rank</th>
                    <th>Design</th>
                    <th>Score</th>
                    <th>Suction (kPa)</th>
                    <th>Shear (kN)</th>
                    <th>Moment (kN·m)</th>
                    <th>Est. Cost</th>
                  </tr>
                </thead>
                <tbody>
                  {comparison.rankings.map((r) => (
                    <tr key={r.name} className={r.rank === 1 ? "top-row" : ""}>
                      <td>#{r.rank}</td>
                      <td>
                        <b>{r.name}</b>
                        <small className="block muted-sm">
                          {r.breached ? "Breach!" : "No breach"} · {r.critical_zone_count} crit
                        </small>
                      </td>
                      <td>
                        <b>{fmt(r.resilience_score, 1)}</b>
                        <small className="block delta">
                          {fmtSigned(r.deltas_vs_baseline.resilience_score_pts, 1)} pts
                        </small>
                      </td>
                      <td>
                        {fmt(r.peak_suction_kpa, 2)}
                        <small className="block delta">
                          {fmtSigned(r.deltas_vs_baseline.peak_suction_pct, 1)}%
                        </small>
                      </td>
                      <td>
                        <div className="bar-cell">
                          <span>{fmt(r.combined_base_shear_kn, 0)}</span>
                          <div className="mini-bar">
                            <div
                              style={{
                                width: `${Math.min(100, (r.combined_base_shear_kn / maxShear) * 100)}%`,
                                background: r.rank === 1 ? "#56e1c1" : "#38bdf8",
                              }}
                            />
                          </div>
                        </div>
                      </td>
                      <td>
                        <div className="bar-cell">
                          <span>{fmt(r.combined_overturning_moment_kn_m, 0)}</span>
                          <div className="mini-bar">
                            <div
                              style={{
                                width: `${Math.min(100, (r.combined_overturning_moment_kn_m / maxMoment) * 100)}%`,
                                background: r.rank === 1 ? "#56e1c1" : "#f59e0b",
                              }}
                            />
                          </div>
                        </div>
                      </td>
                      <td>
                        {r.estimated_envelope_cost_usd !== null
                          ? "$" + Math.round(r.estimated_envelope_cost_usd).toLocaleString("en-US")
                          : "—"}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>

        <div className="panel p-5 flex flex-col items-center">
          <div className="w-full flex items-center justify-between gap-2 mb-2">
            <h3 className="m-0 flex items-center gap-1.5">
              <Compass size={14} /> 360° Polar Wind Sweep
            </h3>
            <select
              className="mini-select"
              value={sweepMetric}
              onChange={(e) => setSweepMetric(e.currentTarget.value as typeof sweepMetric)}
            >
              <option value="overturning_moment_kn_m">Moment (kN·m)</option>
              <option value="base_shear_kn">Base shear (kN)</option>
              <option value="peak_suction_kpa">Peak suction (kPa)</option>
            </select>
          </div>
          {sweep ? (
            <>
              <PolarSweepChart sweep={sweep} metric={sweepMetric} onSelectAngle={onSelectAngle} />
              <div className="sweep-stats">
                <div>
                  <span>Crit. suction</span>
                  <b>
                    {fmt(sweep.max_suction_kpa, 2)} kPa @ {sweep.critical_angle_suction_deg}°
                  </b>
                </div>
                <div>
                  <span>Crit. shear</span>
                  <b>
                    {fmt(sweep.max_base_shear_kn, 0)} kN @ {sweep.critical_angle_shear_deg}°
                  </b>
                </div>
                <div>
                  <span>Crit. moment</span>
                  <b>
                    {fmt(sweep.max_overturning_moment_kn_m, 0)} kN·m @ {sweep.critical_angle_moment_deg}°
                  </b>
                </div>
              </div>
              {onSelectAngle && (
                <p className="hint mt-2">Click any point to inspect that wind angle in 3D.</p>
              )}
            </>
          ) : (
            <p className="hint py-16">{loading ? "Sweeping 360° azimuths…" : "No sweep data yet."}</p>
          )}
        </div>
      </div>
    </section>
  );
}
