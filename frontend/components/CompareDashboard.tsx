"use client";

import { useEffect, useRef, useState } from "react";
import { Plus, RefreshCw, Trash2 } from "lucide-react";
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
  pinned: CandidateInput[];
  maxPinned?: number;
  maxCandidates?: number;
  onPinCurrent: (name: string) => void;
  onRemovePinned: (name: string) => void;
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
        <circle
          key={f}
          cx={cx}
          cy={cy}
          r={rMax * f}
          fill="none"
          stroke="#cbd5e1"
          strokeDasharray={f < 1 ? "3 3" : undefined}
        />
      ))}
      {[0, 45, 90, 135, 180, 225, 270, 315].map((deg) => {
        const rad = (deg * Math.PI) / 180;
        const x2 = cx + Math.cos(rad) * rMax;
        const y2 = cy - Math.sin(rad) * rMax;
        const lx = cx + Math.cos(rad) * (rMax + 18);
        const ly = cy - Math.sin(rad) * (rMax + 18);
        return (
          <g key={deg}>
            <line x1={cx} y1={cy} x2={x2} y2={y2} stroke="#e2e8f0" />
            <text x={lx} y={ly + 4} textAnchor="middle" fill="#64748b" fontSize="10" fontFamily="monospace">
              {deg}°
            </text>
          </g>
        );
      })}
      <polygon points={poly} fill="rgba(29, 78, 216, 0.14)" stroke="#1d4ed8" strokeWidth="1.8" />
      {pts.map(({ x, y, d }) => (
        <circle
          key={d.angle_deg}
          cx={x}
          cy={y}
          r={d.breached ? 5 : 3.5}
          fill={d.breached ? "#dc2626" : "#1d4ed8"}
          stroke="#ffffff"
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
  pinned,
  maxPinned = 6,
  maxCandidates = 10,
  onPinCurrent,
  onRemovePinned,
  onSelectAngle,
}: Props) {
  const [comparison, setComparison] = useState<CompareResult | null>(null);
  const [sweep, setSweep] = useState<WindSweepResult | null>(null);
  const [sweepMetric, setSweepMetric] = useState<
    "base_shear_kn" | "overturning_moment_kn_m" | "peak_suction_kpa"
  >("overturning_moment_kn_m");
  const [includeRefs, setIncludeRefs] = useState(true);
  const [pinName, setPinName] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const reqIdRef = useRef(0);

  async function runComparison(customPinned = pinned, withRefs = includeRefs) {
    const reqId = ++reqIdRef.current;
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
      const optChamfer = Math.min(
        Math.min(design.width, design.depth) * 0.12,
        Math.min(design.width, design.depth) / 2 - 0.1,
      );
      const refs: CandidateInput[] = [
        {
          name: "Unmitigated Reference",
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
          name: "Chamfered + Tapered",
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
          name: "Elevated Hip + Laminated",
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

      const current: CandidateInput = { name: "Current Configuration", building: baseB, materials };
      const pool: CandidateInput[] = [
        current,
        ...customPinned,
        ...(withRefs || customPinned.length === 0 ? refs : []),
      ];
      // Deduplicate by name, ensure at least 2 distinct designs, and respect active API limit.
      const seen = new Set<string>();
      const unique = pool.filter((c) => {
        if (seen.has(c.name)) return false;
        seen.add(c.name);
        return true;
      });
      if (unique.length < 2) {
        for (const ref of refs) {
          if (!seen.has(ref.name)) {
            seen.add(ref.name);
            unique.push(ref);
            break;
          }
        }
      }
      const candidates = unique.slice(0, Math.max(2, maxCandidates));

      const [compRes, sweepRes] = await Promise.all([
        compareCandidates(candidates, hazard, capacity, true),
        runWindSweep(input, 30),
      ]);
      if (reqId !== reqIdRef.current) return;
      setComparison(compRes);
      setSweep(sweepRes);
    } catch {
      if (reqId !== reqIdRef.current) return;
      setError("Comparison service unavailable. Verify the simulation API is reachable.");
    } finally {
      if (reqId === reqIdRef.current) setLoading(false);
    }
  }

  useEffect(() => {
    void runComparison(pinned, includeRefs);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [pinned, includeRefs, maxCandidates]);

  const maxMoment = comparison
    ? Math.max(1, ...comparison.rankings.map((r) => r.combined_overturning_moment_kn_m))
    : 1;
  const maxShear = comparison
    ? Math.max(1, ...comparison.rankings.map((r) => r.combined_base_shear_kn))
    : 1;
  const pinnedNames = new Set(pinned.map((p) => p.name));

  return (
    <section className="page-shell">
      <div className="page-head">
        <div>
          <h1>Design Comparison &amp; Directional Envelope</h1>
          <p className="hint mono mt-1">
            {fmt(hazard.speed, 0)} km/h ({hazard.terrain}) · {fmt(hazard.depth, 1)} m surge ·{" "}
            {hazard.standard.toUpperCase()}
          </p>
        </div>
        <div className="flex items-center gap-2 flex-wrap">
          <input
            type="text"
            className="cad-input"
            aria-label="Pin current design name"
            placeholder="Pin current design as…"
            value={pinName}
            onChange={(e) => setPinName(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && pinned.length < maxPinned) {
                const label = pinName.trim() || `Variant ${pinned.length + 1}`;
                onPinCurrent(label);
                setPinName("");
              }
            }}
          />
          <button
            className="btn"
            disabled={pinned.length >= maxPinned}
            onClick={() => {
              const label = pinName.trim() || `Variant ${pinned.length + 1}`;
              onPinCurrent(label);
              setPinName("");
            }}
          >
            <Plus size={13} /> Pin Variant
          </button>
          <label className="check-row ml-1">
            <input
              type="checkbox"
              checked={includeRefs}
              disabled={pinned.length === 0}
              onChange={(e) => setIncludeRefs(e.currentTarget.checked)}
            />
            <span>Include reference baselines</span>
          </label>
          <button className="btn btn-primary" disabled={loading} onClick={() => void runComparison()}>
            <RefreshCw size={13} className={loading ? "animate-spin" : ""} />
            {loading ? "Evaluating…" : "Recompute"}
          </button>
        </div>
      </div>

      {error && (
        <div className="card mb-4" style={{ borderColor: "#fca5a5", background: "#fef2f2", color: "#991b1b" }}>
          {error}
        </div>
      )}

      <div className="compare-grid">
        <div className="card">
          <div className="flex items-center justify-between gap-2 flex-wrap mb-3">
            <h2 className="card-title">
              Envelope Variant Ranking ({pinned.length}/{maxPinned} pinned)
            </h2>
            {comparison && <span className="badge-ok">Top Ranked: {comparison.recommended}</span>}
          </div>

          {!comparison && loading && <p className="hint">Evaluating design variants…</p>}
          {comparison && (
            <div className="table-wrap">
              <table className="data-table">
                <thead>
                  <tr>
                    <th>#</th>
                    <th>Configuration</th>
                    <th>Index</th>
                    <th>Suction (kPa)</th>
                    <th>Shear (kN)</th>
                    <th>Moment (kN·m)</th>
                    <th />
                  </tr>
                </thead>
                <tbody>
                  {comparison.rankings.map((r) => (
                    <tr key={r.name} className={r.rank === 1 ? "top-row" : ""}>
                      <td className="mono">{r.rank}</td>
                      <td>
                        <strong>{r.name}</strong>
                        <div className="hint">
                          {pinnedNames.has(r.name) ? "Pinned · " : ""}
                          {r.breached ? "Glazing breach" : "Intact"} · {r.critical_zone_count} exceedances
                        </div>
                      </td>
                      <td className="mono">
                        <strong>{fmt(r.resilience_score, 1)}</strong>
                        <div className="hint">{fmtSigned(r.deltas_vs_baseline.resilience_score_pts, 1)}</div>
                      </td>
                      <td className="mono">
                        {fmt(r.peak_suction_kpa, 2)}
                        <div className="hint">{fmtSigned(r.deltas_vs_baseline.peak_suction_pct, 1)}%</div>
                      </td>
                      <td className="mono">
                        <div className="bar-cell">
                          <span>{fmt(r.combined_base_shear_kn, 0)}</span>
                          <div className="mini-bar">
                            <div
                              style={{
                                width: `${Math.min(100, (r.combined_base_shear_kn / maxShear) * 100)}%`,
                                background: r.rank === 1 ? "#1d4ed8" : "#64748b",
                              }}
                            />
                          </div>
                        </div>
                      </td>
                      <td className="mono">
                        <div className="bar-cell">
                          <span>{fmt(r.combined_overturning_moment_kn_m, 0)}</span>
                          <div className="mini-bar">
                            <div
                              style={{
                                width: `${Math.min(100, (r.combined_overturning_moment_kn_m / maxMoment) * 100)}%`,
                                background: r.rank === 1 ? "#1d4ed8" : "#b45309",
                              }}
                            />
                          </div>
                        </div>
                      </td>
                      <td>
                        {pinnedNames.has(r.name) && (
                          <button
                            className="btn-icon"
                            aria-label={`Remove ${r.name}`}
                            title="Remove pinned variant"
                            onClick={() => onRemovePinned(r.name)}
                          >
                            <Trash2 size={13} />
                          </button>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>

        <div className="card flex flex-col items-center">
          <div className="w-full flex items-center justify-between gap-2 mb-2">
            <h2 className="card-title">360° Wind Polar Envelope</h2>
            <select
              className="cad-select"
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
              <div className="sweep-stats mono">
                <div>
                  <span className="hint">Max suction</span>
                  <strong>
                    {fmt(sweep.max_suction_kpa, 2)} kPa @ {sweep.critical_angle_suction_deg}°
                  </strong>
                </div>
                <div>
                  <span className="hint">Max shear</span>
                  <strong>
                    {fmt(sweep.max_base_shear_kn, 0)} kN @ {sweep.critical_angle_shear_deg}°
                  </strong>
                </div>
                <div>
                  <span className="hint">Max moment</span>
                  <strong>
                    {fmt(sweep.max_overturning_moment_kn_m, 0)} kN·m @ {sweep.critical_angle_moment_deg}°
                  </strong>
                </div>
              </div>
              {onSelectAngle && (
                <p className="hint mt-2">Select any azimuth point to inspect that wind angle in 3D.</p>
              )}
            </>
          ) : (
            <p className="hint py-14">{loading ? "Sweeping 360° azimuths…" : "No directional data."}</p>
          )}
        </div>
      </div>
    </section>
  );
}
