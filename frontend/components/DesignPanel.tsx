import { useRef, useState } from "react";
import { Upload, X } from "lucide-react";
import {
  clampChamfer,
  fallbackGlassMaterials,
  fallbackRoofMaterials,
  fmt,
  roofTypes,
  stiltShapes,
  type Design,
  type MaterialsCatalog,
  type MaterialsSelection,
  type MeshUpload,
  type Result,
} from "@/lib/model";
import Slider from "./Slider";

type Props = {
  value: Design;
  onChange: (v: Design) => void;
  materials: MaterialsSelection;
  onMaterialsChange: (m: MaterialsSelection) => void;
  catalog: MaterialsCatalog | null;
  upload: MeshUpload | null;
  onUpload: (u: MeshUpload | null) => void;
  result?: Result;
  capacity: string;
  setCapacity: (v: string) => void;
  pending: boolean;
};

const MAX_UPLOAD_BYTES = 1_400_000;

function bufferToBase64(buffer: ArrayBuffer): string {
  const bytes = new Uint8Array(buffer);
  let binary = "";
  const chunk = 0x8000;
  for (let i = 0; i < bytes.length; i += chunk) {
    binary += String.fromCharCode(...bytes.subarray(i, i + chunk));
  }
  return btoa(binary);
}

export default function DesignPanel({
  value,
  onChange,
  materials,
  onMaterialsChange,
  catalog,
  upload,
  onUpload,
  result,
  capacity,
  setCapacity,
  pending,
}: Props) {
  const fileRef = useRef<HTMLInputElement>(null);
  const [uploadError, setUploadError] = useState("");
  const [dragOver, setDragOver] = useState(false);

  const set = (patch: Partial<Design>) => {
    const next = { ...value, ...patch };
    next.corner_chamfer = clampChamfer(next);
    onChange(next);
  };

  const risk = result?.risk;
  const score = risk?.resilience_score;
  const count = risk?.critical_zones.length ?? 0;
  const barColor = !risk
    ? "#94a3b8"
    : (score ?? 0) < 45
      ? "var(--danger)"
      : count
        ? "var(--warn)"
        : "var(--ok)";

  const maxChamfer = Math.max(
    0.5,
    Math.min(8, Math.floor((Math.min(value.width, value.depth) / 2 - 0.1) * 10) / 10),
  );
  const glassMap = catalog?.glass_facades ?? fallbackGlassMaterials;
  const roofMap = catalog?.roof_panels ?? fallbackRoofMaterials;
  const fos = risk?.structural_summary?.overturning_safety_factor;

  async function handleFile(file: File | null | undefined) {
    setUploadError("");
    if (!file) return;
    const ext = file.name.split(".").pop()?.toLowerCase();
    if (ext !== "stl" && ext !== "obj") {
      setUploadError("Expected a closed .stl or .obj mesh (metres, Z-up).");
      return;
    }
    if (!file.size || file.size > MAX_UPLOAD_BYTES) {
      setUploadError("Choose a non-empty STL/OBJ file up to 1.4 MB.");
      return;
    }
    const buf = await file.arrayBuffer();
    onUpload({
      name: file.name,
      format: ext,
      data_base64: bufferToBase64(buf),
      sizeBytes: file.size,
    });
  }

  return (
    <aside className="inspector" aria-label="Structure properties">
      <div className="inspector-header">
        <h2 className="inspector-title">Structure &amp; Screening</h2>
      </div>

      <div className="score-strip" aria-live="polite" aria-busy={pending}>
        <div className="score-top">
          <span className="field-label">Screening Index</span>
          <span className="score-num" style={{ color: barColor }}>
            {score === undefined ? "—" : Math.round(score)}
            <small> / 100</small>
          </span>
        </div>
        <div className="score-bar">
          <div
            className="score-bar-fill"
            style={{ width: `${score ?? 0}%`, background: barColor }}
          />
        </div>
        <div className="score-meta">
          <span>
            {pending
              ? "Solving…"
              : !risk
                ? "Awaiting solver"
                : count
                  ? `${count} limit exceedance${count > 1 ? "s" : ""}`
                  : "No flagged zones"}
          </span>
          <span>
            {risk ? (risk.surge_assessed ? "Wind + Surge" : "Wind only") : "—"}
          </span>
        </div>
        {fos !== null && fos !== undefined && (
          <div className="score-meta mono">
            <span>Overturning FoS</span>
            <strong style={{ color: fos < 1.5 ? "var(--danger)" : "var(--ok)" }}>
              {fmt(fos, 2)}
            </strong>
          </div>
        )}
        <p className="hint mt-2">Educational estimates only. The index measures modelled capacity margins. Connections, foundations and structural safety remain unverified.</p>
      </div>

      <details className="section" open>
        <summary>Geometry and mesh</summary>
        <div className="section-body">
          {upload ? (
            <div className="upload-chip">
              <div className="min-w-0 grow">
                <strong className="block truncate">{upload.name}</strong>
                <small>
                  {upload.format.toUpperCase()} · {(upload.sizeBytes / 1024).toFixed(1)} KB
                </small>
              </div>
              <button
                className="btn-icon"
                aria-label="Remove uploaded mesh"
                onClick={() => {
                  onUpload(null);
                  setUploadError("");
                  if (fileRef.current) fileRef.current.value = "";
                }}
              >
                <X size={14} />
              </button>
            </div>
          ) : (
            <div
              className={"dropzone " + (dragOver ? "dragover" : "")}
              onDragOver={(e) => {
                e.preventDefault();
                setDragOver(true);
              }}
              onDragLeave={() => setDragOver(false)}
              onDrop={(e) => {
                e.preventDefault();
                setDragOver(false);
                void handleFile(e.dataTransfer.files?.[0]);
              }}
              onClick={() => fileRef.current?.click()}
              role="button"
              tabIndex={0}
              onKeyDown={(e) => {
                if (e.key === "Enter" || e.key === " ") {
                  e.preventDefault();
                  fileRef.current?.click();
                }
              }}
            >
              <Upload size={15} />
              <span>Import STL / OBJ mesh</span>
              <small>Closed Z-up solid in metres (max 1.4 MB)</small>
            </div>
          )}
          <input
            ref={fileRef}
            type="file"
            accept=".stl,.obj"
            hidden
            onChange={(e) => void handleFile(e.currentTarget.files?.[0])}
          />
          {uploadError && <p className="field-error">{uploadError}</p>}

          {!upload && (
            <>
              <Slider
                label="Width (Y)"
                min={4}
                max={80}
                value={value.width}
                unit=" m"
                change={(width) => set({ width })}
              />
              <Slider
                label="Depth (X)"
                min={4}
                max={80}
                value={value.depth}
                unit=" m"
                change={(depth) => set({ depth })}
              />
              <Slider
                label="Eave height (Z)"
                min={3}
                max={100}
                value={value.height}
                unit=" m"
                change={(height) => set({ height })}
              />
            </>
          )}
        </div>
      </details>

      {!upload && (
        <details className="section" open>
          <summary>Aerodynamic Shaping</summary>
          <div className="section-body">
            <Slider
              label="Corner chamfer"
              max={maxChamfer}
              step={0.1}
              value={clampChamfer(value)}
              format={(v) => v.toFixed(1) + " m"}
              change={(corner_chamfer) => set({ corner_chamfer })}
            />
            <Slider
              label="Taper ratio"
              max={45}
              unit="%"
              value={Math.round(value.taper_ratio * 100)}
              change={(v) => set({ taper_ratio: v / 100 })}
            />
            <div>
              <span className="field-label block mb-1.5">Roof profile</span>
              <div className="segmented four" role="group" aria-label="Roof profile">
                {roofTypes.map((rt) => (
                  <button
                    key={rt}
                    aria-pressed={value.roof_type === rt}
                    onClick={() => set({ roof_type: rt })}
                  >
                    {rt === "flat_parapet" ? "Parapet" : rt}
                  </button>
                ))}
              </div>
            </div>
            {value.roof_type !== "flat" && value.roof_type !== "flat_parapet" && (
              <Slider
                label="Roof pitch"
                max={60}
                unit="°"
                value={value.roof_pitch}
                change={(roof_pitch) => set({ roof_pitch })}
              />
            )}
            <Slider
              label="Stilt elevation"
              max={8}
              step={0.1}
              value={value.stilt_height}
              format={(v) => v.toFixed(1) + " m"}
              change={(stilt_height) => set({ stilt_height })}
            />
            {value.stilt_height > 0 && (
              <>
                <div className="segmented" role="group" aria-label="Stilt column shape">
                  {stiltShapes.map((sh) => (
                    <button
                      key={sh}
                      aria-pressed={value.stilt_shape === sh}
                      onClick={() => set({ stilt_shape: sh })}
                    >
                      {sh === "circular" ? "Circular piles" : "Square cols"}
                    </button>
                  ))}
                </div>
                <Slider
                  label="Column count"
                  min={4}
                  max={16}
                  step={2}
                  value={value.stilt_count}
                  change={(stilt_count) => set({ stilt_count })}
                />
              </>
            )}
          </div>
        </details>
      )}

      <details className="section" open>
        <summary>Envelope &amp; Capacities</summary>
        <div className="section-body">
          <label className="select-field">
            <span>Glazing system</span>
            <select
              value={materials.glass}
              onChange={(e) => onMaterialsChange({ ...materials, glass: e.currentTarget.value })}
            >
              {Object.entries(glassMap).map(([id, m]) => (
                <option key={id} value={id}>
                  {(m.name ?? id) + (m.ultimate_kpa ? ` (${m.ultimate_kpa} kPa)` : "")}
                </option>
              ))}
            </select>
          </label>
          <label className="select-field">
            <span>Roof cladding</span>
            <select
              value={materials.roof}
              onChange={(e) => onMaterialsChange({ ...materials, roof: e.currentTarget.value })}
            >
              {Object.entries(roofMap).map(([id, m]) => (
                <option key={id} value={id}>
                  {(m.name ?? id) + (m.ultimate_kpa ? ` (${m.ultimate_kpa} kPa)` : "")}
                </option>
              ))}
            </select>
          </label>
          <label className="num-field">
            Base shear capacity
            <span>
              <input
                type="number"
                min="1"
                step="any"
                placeholder="—"
                value={capacity}
                onChange={(e) => setCapacity(e.target.value)}
              />
              kN
            </span>
          </label>
          <label className="num-field">
            Floor dead load
            <span>
              <input
                type="number"
                min="1"
                step="any"
                placeholder="—"
                value={value.dead_load_kpa ?? ""}
                onChange={(e) => {
                  const raw = e.currentTarget.value;
                  set({ dead_load_kpa: raw && Number(raw) > 0 ? Number(raw) : null });
                }}
              />
              kPa
            </span>
          </label>
        </div>
      </details>
    </aside>
  );
}
