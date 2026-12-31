import { presets, terrains, windStandards, type Hazard } from "@/lib/model";
import Slider from "./Slider";

export default function HazardPanel({
  value,
  onChange,
}: {
  value: Hazard;
  onChange: (v: Hazard) => void;
}) {
  const set = (patch: Partial<Hazard>) => onChange({ ...value, ...patch });

  return (
    <aside className="inspector" aria-label="Boundary conditions">
      <div className="inspector-header">
        <h2 className="inspector-title">Boundary Conditions</h2>
      </div>

      <details className="section" open>
        <summary>Load Cases</summary>
        <div className="section-body">
          <div className="preset-list">
            {presets.map(({ label, speed, depth, terrain }, i) => (
              <button
                key={label}
                className="preset"
                onClick={() => set({ speed, depth, terrain })}
                aria-pressed={speed === value.speed && depth === value.depth && value.terrain === terrain}
              >
                <span>{label}</span>
                <small>{i === 2 ? `${depth.toFixed(1)} m` : `${speed} km/h`}</small>
              </button>
            ))}
          </div>

          <div className="segmented" role="group" aria-label="Wind design standard">
            {windStandards.map((std) => (
              <button
                key={std}
                aria-pressed={value.standard === std}
                onClick={() => set({ standard: std })}
              >
                {std === "is875" ? "IS 875 Part 3" : "ASCE 7-22"}
              </button>
            ))}
          </div>
        </div>
      </details>

      <details className="section" open>
        <summary>Wind Profile</summary>
        <div className="section-body">
          <Slider
            label="Gust speed (10 m)"
            max={320}
            value={value.speed}
            unit=" km/h"
            change={(speed) => set({ speed })}
          />
          <div>
            <Slider
              label="Wind azimuth"
              max={360}
              value={value.angle}
              unit="°"
              change={(angle) => set({ angle })}
            />
            <p className="hint">0° along +X · 90° along +Y</p>
          </div>
          <div>
            <span className="field-label block mb-1.5">Terrain exposure</span>
            <div className="segmented three" role="group" aria-label="Terrain exposure">
              {terrains.map((t) => (
                <button
                  key={t}
                  aria-pressed={value.terrain === t}
                  onClick={() => set({ terrain: t })}
                >
                  {t}
                </button>
              ))}
            </div>
          </div>
        </div>
      </details>

      <details className="section" open>
        <summary>Storm Surge</summary>
        <div className="section-body">
          <Slider
            label="Stillwater depth"
            max={12}
            step={0.1}
            value={value.depth}
            format={(v) => v.toFixed(1) + " m"}
            change={(depth) => set({ depth })}
          />
          <label className="check-row">
            <input type="checkbox" checked={value.surgeAngle === null}
              onChange={(e) => set({ surgeAngle: e.target.checked ? null : value.angle })} />
            Surge follows wind
          </label>
          {value.surgeAngle !== null && (
            <Slider label="Surge angle" max={360} step={1} value={value.surgeAngle}
              format={(v) => v + "°"} change={(surgeAngle) => set({ surgeAngle })} />
          )}
          <Slider
            label="Froude coefficient"
            min={0.5}
            max={1.5}
            step={0.05}
            value={value.froude}
            format={(v) => v.toFixed(2)}
            change={(froude) => set({ froude })}
          />
          <label className="check-row">
            <input
              type="checkbox"
              checked={value.include_breaking_wave}
              onChange={(e) => set({ include_breaking_wave: e.currentTarget.checked })}
            />
            <span>Breaking wave slam</span>
          </label>
          <label className="check-row">
            <input
              type="checkbox"
              checked={value.include_debris}
              onChange={(e) => set({ include_debris: e.currentTarget.checked })}
            />
            <span>Floating debris impact</span>
          </label>
          <label className="num-field">
            Moment capacity
            <span>
              <input
                type="number"
                min="1"
                step="any"
                placeholder="—"
                value={value.moment_capacity_kn_m ?? ""}
                onChange={(e) => {
                  const raw = e.currentTarget.value;
                  set({ moment_capacity_kn_m: raw && Number(raw) > 0 ? Number(raw) : null });
                }}
              />
              kN·m
            </span>
          </label>
        </div>
      </details>
    </aside>
  );
}
