import { SlidersHorizontal, ShieldCheck, TriangleAlert } from "lucide-react";
import type { Design, Result } from "@/lib/model";
import Slider from "./Slider";

type Props = {
  value: Design; onChange: (v: Design) => void; result?: Result;
  capacity: string; setCapacity: (v: string) => void; pending: boolean;
};

export default function DesignPanel({ value, onChange, result, capacity, setCapacity, pending }: Props) {
  const set = (patch: Partial<Design>) => onChange({ ...value, ...patch });
  const risk = result?.risk, score = risk?.resilience_score;
  const count = risk?.critical_zones.length ?? 0;
  const color = count ? "#ffb775" : "var(--accent)";
  return <div className="design flex flex-col gap-4">
    <section className="panel score">
      <h2><ShieldCheck/>Resilience score</h2>
      <div className="flex items-center gap-4 score-body" aria-live="polite" aria-busy={pending}>
        <div className="gauge">
          <svg viewBox="0 0 100 100" aria-hidden="true">
            <circle cx="50" cy="50" r="44" stroke="#273646"/>
            <circle cx="50" cy="50" r="44" stroke={color} pathLength="100" strokeLinecap="round"
              strokeDasharray={score ? score + " 100" : "0 100"} transform="rotate(-90 50 50)" />
          </svg>
          <strong>{score === undefined ? "–" : Math.round(score)}<small>/ 100</small></strong>
        </div>
        <div className="score-status">
          <b style={{color}}>{pending ? "Updating…" : !risk ? "Unavailable" : count ?
            <><TriangleAlert size={14}/> {count} weak zone{count > 1 ? "s" : ""}</> : "No weak zones"}</b>
          <p>{risk ? risk.surge_assessed ? "Assessed loads" : "Wind-only score" : "Awaiting solver"}</p>
        </div>
      </div>
    </section>
    <section className="panel grow">
      <h2><SlidersHorizontal/>Building design</h2>
      <div className="panel-body">
        <div className="controls">
          <Slider label="Corner chamfer" max={3} step={0.1} value={value.corner_chamfer}
            format={v => v.toFixed(1) + " m"} change={corner_chamfer => set({corner_chamfer})}/>
          <Slider label="Taper ratio" max={45} unit="%" value={Math.round(value.taper_ratio * 100)}
            change={v => set({taper_ratio: v / 100})}/>
          <Slider label="Roof pitch" max={60} unit="°" value={value.roof_pitch}
            change={roof_pitch => set({roof_pitch})}/>
          <Slider label="Stilt height" max={8} step={0.1} value={value.stilt_height}
            format={v => v.toFixed(1) + " m"} change={stilt_height => set({stilt_height})}/>
        </div>
        <hr/>
        <label className="capacity">Base shear capacity
          <span><input type="number" min="1" step="any" placeholder="Optional" value={capacity}
            onChange={e => setCapacity(e.target.value)}/> kN</span>
        </label>
        <p className="hint">{!capacity ? "Add capacity to assess surge risk." : Number(capacity) < 1 ?
          "Enter at least 1 kN." : "Surge load included in the score."}</p>
      </div>
    </section>
  </div>;
}
