"use client";

import dynamic from "next/dynamic";
import { useEffect, useState } from "react";
import {
  FileText,
  Wind,
  Waves,
  RotateCcw,
  Scan,
  Pause,
  Play,
  Maximize,
  Minimize,
  Layers,
  ArrowUpFromLine,
  MoveHorizontal,
  MousePointer2,
  AlertCircle,
  GitCompareArrows,
  History,
  Box,
  Compass,
  RotateCw,
} from "lucide-react";
import HazardPanel from "@/components/HazardPanel";
import DesignPanel from "@/components/DesignPanel";
import ReportDrawer from "@/components/ReportDrawer";
import CompareDashboard from "@/components/CompareDashboard";
import HistoryPanel from "@/components/HistoryPanel";
import { fetchMaterials, historyEnabled } from "@/lib/api";
import {
  fmt,
  PRESSURE_LIMIT_KPA,
  initialDesign,
  initialHazard,
  initialMaterials,
  metrics,
  requestFor,
  type Design,
  type Hazard,
  type MaterialsCatalog,
  type MaterialsSelection,
  type MeshUpload,
  type SavedSimulationRecord,
} from "@/lib/model";
import { useSimulation } from "@/lib/useSimulation";

const SimulationCanvas = dynamic(() => import("@/components/SimulationCanvas"), { ssr: false });

const defaults = { heat: true, wind: true, water: true, forces: true, paused: false };
const layers = [
  ["heat", "Pressure", Layers],
  ["wind", "Wind", Wind],
  ["water", "Water", Waves],
  ["forces", "Forces", Compass],
] as const;

type Tab = "studio" | "compare" | "history";

export default function Home() {
  const [tab, setTab] = useState<Tab>("studio");
  const [design, setDesign] = useState<Design>(initialDesign);
  const [hazard, setHazard] = useState<Hazard>(initialHazard);
  const [materials, setMaterials] = useState<MaterialsSelection>(initialMaterials);
  const [catalog, setCatalog] = useState<MaterialsCatalog | null>(null);
  const [upload, setUpload] = useState<MeshUpload | null>(null);
  const [capacity, setCapacity] = useState("");
  const [report, setReport] = useState(false);
  const [view, setView] = useState(defaults);
  const [expanded, setExpanded] = useState(false);
  const [resetId, resetCamera] = useState(0);

  const [canSave, setCanSave] = useState(false);
  useEffect(() => {
    historyEnabled().then(setCanSave).catch(() => setCanSave(false));
    fetchMaterials()
      .then(setCatalog)
      .catch(() => {
        // Fallback options remain active if catalog fetch fails.
      });
  }, []);

  const capVal = Number(capacity) >= 1 ? Number(capacity) : null;
  const input = requestFor(design, hazard, capVal, materials, upload);
  const { result, pending, error, errorMessage, retry } = useSimulation(input);
  const loads = result && metrics(result);

  function reset() {
    setDesign(initialDesign);
    setHazard(initialHazard);
    setMaterials(initialMaterials);
    setUpload(null);
    setCapacity("");
    setView(defaults);
    resetCamera((id) => id + 1);
    if (error) retry();
  }

  function loadSaved(rec: SavedSimulationRecord) {
    const reqB = rec.request.building;
    if (reqB) {
      setUpload(null);
      setDesign({
        width: reqB.width,
        depth: reqB.depth,
        height: reqB.height,
        corner_chamfer: reqB.corner_chamfer,
        taper_ratio: reqB.taper_ratio,
        roof_pitch: reqB.roof_pitch,
        roof_type: reqB.roof_type ?? "gable",
        stilt_height: reqB.stilt_height,
        stilt_shape: reqB.stilt_shape ?? "square",
        stilt_count: reqB.stilt_count ?? 4,
        dead_load_kpa: reqB.dead_load_kpa ?? null,
      });
    }
    setHazard({
      speed: Math.round(rec.request.wind.speed_m_s * 3.6),
      angle: rec.request.wind.angle_deg ?? 0,
      surgeAngle: rec.request.surge.angle_deg ?? null,
      terrain: rec.request.wind.terrain,
      depth: rec.request.surge.depth_m,
      froude: rec.request.surge.froude ?? 0.7,
      standard: rec.request.wind.standard ?? "is875",
      include_breaking_wave: rec.request.surge.include_breaking_wave ?? false,
      include_debris: rec.request.surge.include_debris ?? false,
      moment_capacity_kn_m: rec.request.surge.moment_capacity_kn_m ?? null,
    });
    setMaterials(rec.request.materials);
    setCapacity(rec.request.surge.shear_capacity_kn ? String(rec.request.surge.shear_capacity_kn) : "");
    setTab("studio");
  }

  return (
    <main>
      <header>
        <div className="brand">
          <Wind size={26} strokeWidth={2.4} />
          <span>Galeform</span>
        </div>
        <span className="subtitle">MDP Wind &amp; Surge</span>

        <nav className="tabs" aria-label="Workspace views">
          <button aria-pressed={tab === "studio"} onClick={() => setTab("studio")}>
            <Box size={15} />
            <span>3D Studio</span>
          </button>
          <button disabled={!!upload} title={upload ? "Comparison requires a parametric design" : undefined} aria-pressed={tab === "compare"} onClick={() => setTab("compare")}>
            <GitCompareArrows size={15} />
            <span>Compare</span>
          </button>
          {canSave && <button aria-pressed={tab === "history"} onClick={() => setTab("history")}>
            <History size={15} />
            <span>History</span>
          </button>}
        </nav>

        <div className="ml-auto flex items-center gap-2.5">
          <span role="status" className={"status " + (error ? "offline" : pending ? "busy" : "")}>
            {error ? "Solver offline" : pending ? "Simulating" : "Solver connected"}
          </span>
          <button
            className="outline-btn reset"
            aria-label="Reset simulation"
            title="Reset simulation"
            onClick={reset}
          >
            <RotateCcw size={15} />
            <span>Reset</span>
          </button>
          <button
            className="primary report-btn"
            disabled={!result || pending}
            onClick={() => setReport(true)}
          >
            <FileText size={16} />
            <span>View report</span>
          </button>
        </div>
      </header>

      {tab === "studio" && (
        <div className="workspace">
          <HazardPanel value={hazard} onChange={setHazard} />
          <section
            className={"middle " + (expanded ? "expanded" : "")}
            onKeyDown={(e) => {
              if (e.key === "Escape") setExpanded(false);
            }}
          >
            <div className="viewport panel">
              <div className="scene">
                <SimulationCanvas
                  {...view}
                  design={design}
                  hazard={hazard}
                  result={result}
                  upload={upload}
                  resetId={resetId}
                />
              </div>
              <div className="view-top">
                <div className="tools">
                  {layers.map(([key, label, Icon]) => (
                    <button
                      key={key}
                      aria-pressed={view[key]}
                      onClick={() => setView({ ...view, [key]: !view[key] })}
                    >
                      <Icon size={15} />
                      <span>{label}</span>
                    </button>
                  ))}
                </div>
                <button
                  className="icon"
                  aria-label={expanded ? "Exit full view" : "Expand view"}
                  onClick={() => setExpanded(!expanded)}
                >
                  {expanded ? <Minimize /> : <Maximize />}
                </button>
              </div>
              {error && (
                <div className="error" role="alert">
                  <AlertCircle size={17} />
                  <span>{errorMessage || "Simulation unavailable. Check the API."}</span>
                  <button onClick={retry}>Retry</button>
                </div>
              )}
              {result?.wind.breached && (
                <div className="breach-pill" role="status">
                  Glazing breach detected — internal pressure elevated
                </div>
              )}
              <div className="view-bottom">
                {view.heat && result ? (
                  <div className="legend">
                    <div className="flex justify-between items-center">
                      <b title="Interpolated zone estimates, clipped at the scale limits">Pressure estimate</b>
                      <small>kPa</small>
                    </div>
                    <div className="spectrum" />
                    <div className="flex justify-between">
                      <span>
                        Push<small>≥ +{PRESSURE_LIMIT_KPA}</small>
                      </span>
                      <span>
                        0<small>kPa</small>
                      </span>
                      <span>
                        Suction<small>≤ −{PRESSURE_LIMIT_KPA}</small>
                      </span>
                    </div>
                  </div>
                ) : (
                  <span />
                )}
                <div className="tools">
                  <button
                    className="icon"
                    title="Reset camera"
                    aria-label="Reset camera"
                    onClick={() => resetCamera((v) => v + 1)}
                  >
                    <Scan />
                  </button>
                  <button
                    className="icon"
                    title={view.paused ? "Resume" : "Pause"}
                    aria-label={view.paused ? "Resume animation" : "Pause animation"}
                    onClick={() => setView({ ...view, paused: !view.paused })}
                  >
                    {view.paused ? <Play /> : <Pause />}
                  </button>
                </div>
              </div>
            </div>
            <div className="metrics panel" aria-busy={pending}>
              <div>
                <span>
                  <ArrowUpFromLine />
                  Roof uplift
                </span>
                <b>
                  {loads ? fmt(loads.roof_uplift_kpa, 2) : "—"} <small>kPa</small>
                </b>
              </div>
              <div>
                <span>
                  <MoveHorizontal />
                  Base shear
                </span>
                <b>
                  {result ? fmt(result.surge.base_shear_kn) : "—"} <small>kN</small>
                </b>
              </div>
              <div>
                <span>
                  <RotateCw />
                  Overturning
                </span>
                <b>
                  {loads ? fmt(loads.combined_moment_kn_m, 0) : "—"} <small>kN·m</small>
                </b>
              </div>
              <div>
                <span>
                  <Waves />
                  Peak depth
                </span>
                <b>
                  {result ? fmt(result.surge.grid.max_depth_m, 2) : "—"} <small>m</small>
                </b>
              </div>
            </div>
          </section>
          <DesignPanel
            value={design}
            onChange={setDesign}
            materials={materials}
            onMaterialsChange={setMaterials}
            catalog={catalog}
            upload={upload}
            onUpload={setUpload}
            capacity={capacity}
            setCapacity={setCapacity}
            pending={pending}
            result={result}
          />
        </div>
      )}

      {tab === "compare" && (
        <CompareDashboard
          design={design}
          hazard={hazard}
          materials={materials}
          capacity={capVal}
          input={input}
          onSelectAngle={(angle) => {
            setHazard({ ...hazard, angle });
            setTab("studio");
          }}
        />
      )}

      {canSave && tab === "history" && <HistoryPanel currentInput={input} onLoad={loadSaved} />}

      <footer>
        <span>
          {upload
            ? `Custom ${upload.format.toUpperCase()}: ${upload.name}`
            : `${fmt(design.width, 0)} m wide × ${fmt(design.depth, 0)} m deep × ${fmt(design.height, 0)} m high`}
        </span>
        <span>
          <MousePointer2 size={13} />
          Drag to orbit · Scroll to zoom · Right-drag to pan
        </span>
        <span>MDP screening model · {hazard.standard.toUpperCase()}</span>
      </footer>

      {report && result && (
        <ReportDrawer
          result={result}
          input={input}
          angle={hazard.angle}
          close={() => setReport(false)}
        />
      )}
    </main>
  );
}
