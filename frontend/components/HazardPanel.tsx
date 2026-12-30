import { Wind, Waves, Tornado, CloudRainWind } from "lucide-react";
import { presets, terrains, type Hazard } from "@/lib/model";
import Slider from "./Slider";

const icons = [CloudRainWind, Tornado, Waves];

export default function HazardPanel({ value, onChange }: { value: Hazard; onChange: (v: Hazard) => void }) {
  const set = (patch: Partial<Hazard>) => onChange({ ...value, ...patch });
  return <section className="panel hazards">
    <h2><Wind />Hazard settings</h2>
    <div className="panel-body">
      <h3>Storm presets</h3>
      <div className="grid gap-2 presets">{presets.map(({label, speed, depth, terrain}, i) => {
        const Icon = icons[i];
        return <button key={label} className="preset" onClick={() => set({ speed, depth, terrain })}
          aria-pressed={speed === value.speed && depth === value.depth && value.terrain === terrain}>
          <Icon size={19}/><span>{label}</span><small>{i === 2 ? depth + " m" : speed + " km/h"}</small>
        </button>;
      })}</div>
      <hr/>
      <div className="controls">
        <Slider label="Wind speed" max={320} value={value.speed} unit=" km/h" change={speed => set({speed})}/>
        <div>
          <Slider label="Wind angle" max={360} value={value.angle} unit="°" change={angle => set({angle})}/>
          <p className="hint">Scene bearing only · fixed +X loads</p>
        </div>
        <div className="terrain">
          <Slider label="Terrain" max={2} value={terrains.indexOf(value.terrain)}
            format={i => terrains[i]} change={i => set({terrain: terrains[i]})}/>
          <div className="flex justify-between">{terrains.map(t =>
            <button key={t} aria-pressed={value.terrain === t} onClick={() => set({terrain:t})}>{t}</button>)}</div>
        </div>
        <Slider label="Surge height" max={6} step={0.1} value={value.depth} format={v => v.toFixed(1) + " m"}
          change={depth => set({depth})}/>
      </div>
    </div>
  </section>;
}
