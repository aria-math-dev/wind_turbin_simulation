"use client";

import dynamic from "next/dynamic";
import { useState } from "react";
import { FileText, Wind, Waves, RotateCcw, Scan, Pause, Play, Maximize, Minimize,
  Layers, ArrowUpFromLine, MoveHorizontal, MousePointer2, AlertCircle } from "lucide-react";
import HazardPanel from "@/components/HazardPanel";
import DesignPanel from "@/components/DesignPanel";
import ReportDrawer from "@/components/ReportDrawer";
import { initialDesign, initialHazard, requestFor, metrics, fmt } from "@/lib/model";
import { useSimulation } from "@/lib/useSimulation";

const SimulationCanvas = dynamic(() => import("@/components/SimulationCanvas"), { ssr: false });
const defaults = { heat: true, wind: true, water: true, paused: false };
const layers = [["heat","Pressure",Layers], ["wind","Wind",Wind], ["water","Water",Waves]] as const;

export default function Home() {
  const [design,setDesign] = useState(initialDesign);
  const [hazard,setHazard] = useState(initialHazard);
  const [capacity,setCapacity] = useState("");
  const [report,setReport] = useState(false);
  const [view,setView] = useState(defaults);
  const [expanded,setExpanded] = useState(false);
  const [resetId,resetCamera] = useState(0);
  const input = requestFor(design, hazard, Number(capacity) >= 1 ? Number(capacity) : null);
  const { result, pending, error, retry } = useSimulation(input);
  const loads = result && metrics(input,result);
  const pressures = result?.wind.surfaces.map(s => s.pressure_kpa) ?? [];
  function reset() {
    setDesign(initialDesign); setHazard(initialHazard); setCapacity("");
    setView(defaults); resetCamera(id => id + 1);
    if (error) retry();
  }
  return <main>
    <header>
      <div className="brand"><Wind size={29} strokeWidth={2.4}/><span>Galeform</span></div>
      <span className="subtitle">Wind &amp; surge simulator</span>
      <div className="ml-auto flex items-center gap-3">
        <span role="status" className={"status " + (error ? "offline" : pending ? "busy" : "")}>
          {error ? "Solver offline" : pending ? "Simulating" : "Solver connected"}</span>
        <button className="outline-btn reset" aria-label="Reset simulation" title="Reset simulation" onClick={reset}>
          <RotateCcw size={15}/><span>Reset</span></button>
        <button className="primary" disabled={!result || pending} onClick={() => setReport(true)}>
          <FileText size={16}/>View report</button>
      </div>
    </header>
    <div className="workspace">
      <HazardPanel value={hazard} onChange={setHazard}/>
      <section className={"middle " + (expanded ? "expanded" : "")}
        onKeyDown={e => { if (e.key === "Escape") setExpanded(false); }}>
        <div className="viewport panel">
          <div className="scene">
            <SimulationCanvas {...view} design={design} hazard={hazard} result={result} resetId={resetId}/>
          </div>
          <div className="view-top">
            <div className="tools">{layers.map(([key,label,Icon]) =>
              <button key={key} aria-pressed={view[key]} onClick={() => setView({...view,[key]:!view[key]})}>
                <Icon size={15}/>{label}</button>)}</div>
            <button className="icon" aria-label={expanded ? "Exit full view" : "Expand view"}
              onClick={() => setExpanded(!expanded)}>{expanded ? <Minimize/> : <Maximize/>}</button>
          </div>
          {error && <div className="error" role="alert"><AlertCircle size={17}/>
            Simulation unavailable. Check the API.<button onClick={retry}>Retry</button></div>}
          <div className="view-bottom">
            {view.heat && result ? <div className="legend">
              <div className="flex justify-between items-center"><b>Surface pressure</b><small>kPa</small></div>
              <div className="spectrum"/>
              <div className="flex justify-between">
                <span>Compression<small>+{fmt(Math.max(0, ...pressures), 2)}</small></span>
                <span>Safe<small>0</small></span>
                <span>Suction<small>{fmt(Math.min(0, ...pressures), 2)}</small></span>
              </div>
            </div> : <span/>}
            <div className="tools">
              <button className="icon" title="Reset camera" aria-label="Reset camera" onClick={() => resetCamera(v => v+1)}><Scan/></button>
              <button className="icon" title={view.paused ? "Resume" : "Pause"} aria-label={view.paused ? "Resume animation" : "Pause animation"}
                onClick={() => setView({...view,paused:!view.paused})}>{view.paused ? <Play/> : <Pause/>}</button>
            </div>
          </div>
        </div>
        <div className="metrics panel" aria-busy={pending}>
          <div><span><ArrowUpFromLine/>Roof uplift</span><b>{loads ? fmt(loads.roof_uplift_kpa,2) : "—"} <small>kPa</small></b></div>
          <div><span><MoveHorizontal/>Base shear</span><b>{result ? fmt(result.surge.base_shear_kn) : "—"} <small>kN</small></b></div>
          <div><span><Waves/>Peak depth</span><b>{result ? fmt(result.surge.grid.max_depth_m,2) : "—"} <small>m</small></b></div>
        </div>
      </section>
      <DesignPanel value={design} onChange={setDesign} capacity={capacity} setCapacity={setCapacity}
        pending={pending} result={result}/>
    </div>
    <footer><span>20 m wide × 16 m deep × 12 m high</span>
      <span><MousePointer2 size={13}/>Drag to orbit · Scroll to zoom</span>
      <span>Preliminary screening only</span></footer>
    {report && result && <ReportDrawer result={result} input={input} angle={hazard.angle} close={() => setReport(false)}/>}
  </main>;
}
