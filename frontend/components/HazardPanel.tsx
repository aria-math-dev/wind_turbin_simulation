import { Wind, Waves, Tornado, CloudRainWind } from "lucide-react";
import { presets, terrains, windStandards, type Hazard } from "@/lib/model";
import Slider from "./Slider";

const icons = [CloudRainWind, Tornado, Waves];

export default function HazardPanel({
  value,
  onChange,
}: {
  value: Hazard;
  onChange: (v: Hazard) => void;
}) {
  const set = (patch: Partial<Hazard>) => onChange({ ...value, ...patch });
  return (
    <section className="panel hazards">
      <h2>
        <Wind />
        Hazard settings
      </h2>
      <div className="panel-body">
        <h3>Storm presets</h3>
        <div className="grid gap-2 presets">
          {presets.map(({ label, speed, depth, terrain }, i) => {
            const Icon = icons[i];
            return (
              <button
                key={label}
                className="preset"
                onClick={() => set({ speed, depth, terrain })}
                aria-pressed={speed === value.speed && depth === value.depth && value.terrain === terrain}
              >
                <Icon size={18} />
                <span>{label}</span>
                <small>{i === 2 ? depth + " m" : speed + " km/h"}</small>
              </button>
            );
          })}
        </div>

        <hr />

        <h3>Wind code standard</h3>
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

        <hr />

        <div className="controls">
          <Slider
            label="Wind speed"
            max={320}
            value={value.speed}
            unit=" km/h"
            change={(speed) => set({ speed })}
          />
          <div>
            <Slider
              label="Wind angle"
              max={360}
              value={value.angle}
              unit="°"
              change={(angle) => set({ angle })}
            />
            <p className="hint">Real 360° solver azimuth · 0° = +X, 90° = +Y</p>
          </div>
          <div className="terrain">
            <Slider
              label="Terrain"
              max={2}
              value={terrains.indexOf(value.terrain)}
              format={(i) => terrains[i]}
              change={(i) => set({ terrain: terrains[i] })}
            />
            <div className="flex justify-between">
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
          <Slider
            label="Surge height"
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
            label="Surge Froude"
            min={0.5}
            max={1.5}
            step={0.05}
            value={value.froude}
            format={(v) => v.toFixed(2)}
            change={(froude) => set({ froude })}
          />
        </div>

        <div className="checks">
          <label className="check-row">
            <input
              type="checkbox"
              checked={value.include_breaking_wave}
              onChange={(e) => set({ include_breaking_wave: e.currentTarget.checked })}
            />
            <span>Breaking wave slam (FEMA P-55)</span>
          </label>
          <label className="check-row">
            <input
              type="checkbox"
              checked={value.include_debris}
              onChange={(e) => set({ include_debris: e.currentTarget.checked })}
            />
            <span>Floating debris impact</span>
          </label>
        </div>

        <hr />
        <label className="capacity">
          Moment capacity
          <span>
            <input
              type="number"
              min="1"
              step="any"
              placeholder="Optional"
              value={value.moment_capacity_kn_m ?? ""}
              onChange={(e) => {
                const raw = e.currentTarget.value;
                set({ moment_capacity_kn_m: raw && Number(raw) > 0 ? Number(raw) : null });
              }}
            />{" "}
            kN·m
          </span>
        </label>
      </div>
    </section>
  );
}
