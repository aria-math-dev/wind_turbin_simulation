"use client";

import dynamic from "next/dynamic";
import { useEffect, useState } from "react";
import {
  RotateCcw,
  Scan,
  Pause,
  Play,
  Maximize2,
  Minimize2,
  FileText,
  Pin,
} from "lucide-react";
import HazardPanel from "@/components/HazardPanel";
import DesignPanel from "@/components/DesignPanel";
import ReportDrawer from "@/components/ReportDrawer";
import CompareDashboard from "@/components/CompareDashboard";
import HistoryPanel from "@/components/HistoryPanel";
import { fetchCapabilities, fetchMaterials, type ApiCapabilities, type CandidateInput } from "@/lib/api";
import {
  clampChamfer,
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
  ["heat", "Pressure"],
  ["wind", "Streamlines"],
  ["water", "Surge"],
  ["forces", "Compass"],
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
  const [pinned, setPinned] = useState<CandidateInput[]>([]);
  const [view, setView] = useState(defaults);
  const [expanded, setExpanded] = useState(false);
  const [resetId, resetCamera] = useState(0);

  const [capabilities, setCapabilities] = useState<ApiCapabilities>({
    historyEnabled: false,
    maxCompareCandidates: 4,
  });
  const canSave = capabilities.historyEnabled;
  const maxPinned = Math.max(1, Math.min(6, capabilities.maxCompareCandidates - 1));

  useEffect(() => {
    fetchCapabilities()
      .then((caps) => {
        setCapabilities(caps);
        const capPinned = Math.max(1, Math.min(6, caps.maxCompareCandidates - 1));
        setPinned((prev) => prev.slice(-capPinned));
      })
      .catch(() => setCapabilities({ historyEnabled: false, maxCompareCandidates: 4 }));
    fetchMaterials()
      .then(setCatalog)
      .catch(() => {
        // Built-in fallback catalog remains available.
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

  function pinCurrent(name: string) {
    if (upload) return;
    const raw = name.trim();
    const label =
      !raw || raw.toLowerCase() === "current configuration"
        ? `Variant ${pinned.length + 1}`
        : raw.slice(0, 80);
    const candidate: CandidateInput = {
      name: label,
      building: {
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
      },
      materials: { ...materials },
    };
    setPinned((prev) => [...prev.filter((item) => item.name !== label), candidate].slice(-maxPinned));
  }

  function removePinned(name: string) {
    setPinned((prev) => prev.filter((item) => item.name !== name));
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
      <header className="topbar">
        <div className="brand">
          <span className="brand-mark">Galeform</span>
          <span className="brand-sub">Wind &amp; Coastal Surge</span>
        </div>

        <nav className="tabs" aria-label="Workspace views">
          <button aria-pressed={tab === "studio"} onClick={() => setTab("studio")}>
            Viewport
          </button>
          <button
            disabled={!!upload}
            title={upload ? "Comparison requires a parametric design" : undefined}
            aria-pressed={tab === "compare"}
            onClick={() => setTab("compare")}
          >
            Compare{pinned.length ? ` (${pinned.length})` : ""}
          </button>
          {canSave && <button aria-pressed={tab === "history"} onClick={() => setTab("history")}>
            History
          </button>}
        </nav>

        <div className="topbar-right">
          <span
            role="status"
            className={"status-pill " + (error ? "offline" : pending ? "busy" : "")}
          >
            {error ? "SOLVER OFFLINE" : pending ? "SOLVING" : "READY"}
          </span>
          <button
            className="btn"
            aria-label="Pin current design to comparison"
            title={
              upload
                ? "Comparison requires a parametric design"
                : `Pin current design to Compare tab (${pinned.length}/${maxPinned})`
            }
            disabled={!!upload || pinned.length >= maxPinned}
            onClick={() => pinCurrent(`Variant ${pinned.length + 1}`)}
          >
            <Pin size={13} />
            <span className="reset-label">Pin</span>
          </button>
          <button
            className="btn"
            aria-label="Reset simulation"
            title="Reset simulation"
            onClick={reset}
          >
            <RotateCcw size={13} />
            <span className="reset-label">Reset</span>
          </button>
          <button
            className="btn btn-primary report-btn"
            aria-label="Report"
            disabled={!result || pending}
            onClick={() => setReport(true)}
          >
            <FileText size={13} />
            <span className="report-label">Report</span>
          </button>
        </div>
      </header>

      {tab === "studio" && (
        <div className="workbench">
          <HazardPanel value={hazard} onChange={setHazard} />

          <section
            className={"viewport-col " + (expanded ? "expanded" : "")}
            onKeyDown={(e) => {
              if (e.key === "Escape") setExpanded(false);
            }}
          >
            <div className="viewport">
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

              <div className="hud-top">
                <div className="hud-group" role="group" aria-label="Viewport layers">
                  {layers.map(([key, label]) => (
                    <button
                      key={key}
                      aria-pressed={view[key]}
                      onClick={() => setView({ ...view, [key]: !view[key] })}
                    >
                      {label}
                    </button>
                  ))}
                </div>
                <div className="hud-group">
                  <button
                    className="hud-icon"
                    aria-label={expanded ? "Exit full view" : "Expand view"}
                    title={expanded ? "Exit full view" : "Expand view"}
                    onClick={() => setExpanded(!expanded)}
                  >
                    {expanded ? <Minimize2 size={14} /> : <Maximize2 size={14} />}
                  </button>
                </div>
              </div>

              {error && (
                <div className="hud-alert" role="alert">
                  <span>{errorMessage || "Simulation unavailable. Check API configuration."}</span>
                  <button onClick={retry}>Retry</button>
                </div>
              )}

              {result?.wind.breached && (
                <div className="hud-breach" role="status">
                  GLAZING BREACH · INTERNAL PRESSURE +0.70
                </div>
              )}

              <div className="hud-bottom">
                {view.heat && result ? (
                  <div className="legend">
                    <div className="legend-head">
                      <span>Pressure estimate</span>
                      <span className="mono">kPa</span>
                    </div>
                    <div className="spectrum-rdbu" />
                    <div className="legend-ticks">
                      <span>≥ +{PRESSURE_LIMIT_KPA} push</span>
                      <span>0.00</span>
                      <span>≤ −{PRESSURE_LIMIT_KPA} suction</span>
                    </div>
                  </div>
                ) : (
                  <span />
                )}
                <div className="hud-group">
                  <button
                    className="hud-icon"
                    title="Reset camera"
                    aria-label="Reset camera"
                    onClick={() => resetCamera((v) => v + 1)}
                  >
                    <Scan size={14} />
                  </button>
                  <button
                    className="hud-icon"
                    title={view.paused ? "Resume animation" : "Pause animation"}
                    aria-label={view.paused ? "Resume animation" : "Pause animation"}
                    onClick={() => setView({ ...view, paused: !view.paused })}
                  >
                    {view.paused ? <Play size={14} /> : <Pause size={14} />}
                  </button>
                </div>
              </div>
            </div>

            <div className="telemetry" aria-busy={pending}>
              <div className="telemetry-cell">
                <div className="telemetry-label">Peak Roof Uplift</div>
                <div className="telemetry-val">
                  {loads ? fmt(loads.roof_uplift_kpa, 2) : "—"}
                  <small>kPa</small>
                </div>
              </div>
              <div className="telemetry-cell">
                <div className="telemetry-label">Surge Base Shear</div>
                <div className="telemetry-val">
                  {result ? fmt(result.surge.base_shear_kn, 0) : "—"}
                  <small>kN</small>
                </div>
              </div>
              <div className="telemetry-cell">
                <div className="telemetry-label">Combined Moment</div>
                <div className="telemetry-val">
                  {loads ? fmt(loads.combined_moment_kn_m, 0) : "—"}
                  <small>kN·m</small>
                </div>
              </div>
              <div className="telemetry-cell">
                <div className="telemetry-label">Peak Surge Depth</div>
                <div className="telemetry-val">
                  {result ? fmt(result.surge.grid.max_depth_m, 2) : "—"}
                  <small>m</small>
                </div>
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
          pinned={pinned}
          maxPinned={maxPinned}
          maxCandidates={capabilities.maxCompareCandidates}
          onPinCurrent={pinCurrent}
          onRemovePinned={removePinned}
          onSelectAngle={(angle) => {
            setHazard({ ...hazard, angle });
            setTab("studio");
          }}
        />
      )}

      {canSave && tab === "history" && <HistoryPanel currentInput={input} onLoad={loadSaved} />}

      <footer className="statusbar">
        <span>
          {upload
            ? `MESH ${upload.format.toUpperCase()} · ${upload.name}`
            : `ENVELOPE ${fmt(design.width, 0)}×${fmt(design.depth, 0)}×${fmt(design.height, 0)} m · θ=${hazard.angle}°`}
        </span>
        <span>LMB Orbit · Scroll Zoom · RMB Pan</span>
        <span>{hazard.standard.toUpperCase()} · Preliminary Screening</span>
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
