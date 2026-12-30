import { useRef, useState } from "react";
import {
  SlidersHorizontal,
  ShieldCheck,
  TriangleAlert,
  UploadCloud,
  X,
  Box,
} from "lucide-react";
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
  const color = !risk ? "var(--muted)" : count && (score ?? 100) < 50 ? "#ff6b7d" : count ? "#ffb775" : "var(--accent)";
  const maxChamfer = Math.max(0.5, Math.min(8, Math.floor((Math.min(value.width, value.depth) / 2 - 0.1) * 10) / 10));

  const glassMap = catalog?.glass_facades ?? fallbackGlassMaterials;
  const roofMap = catalog?.roof_panels ?? fallbackRoofMaterials;
  const fos = risk?.structural_summary?.overturning_safety_factor;

  async function handleFile(file: File | null | undefined) {
    setUploadError("");
    if (!file) return;
    const ext = file.name.split(".").pop()?.toLowerCase();
    if (ext !== "stl" && ext !== "obj") {
      setUploadError("Upload a closed .stl or .obj mesh file (in metres, Z-up).");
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
    <div className="design flex flex-col gap-4">
      <section className="panel score">
        <h2>
          <ShieldCheck />
          Resilience score
        </h2>
        <div className="flex items-center gap-4 score-body" aria-live="polite" aria-busy={pending}>
          <div className="gauge">
            <svg viewBox="0 0 100 100" aria-hidden="true">
              <circle cx="50" cy="50" r="44" stroke="#273646" />
              <circle
                cx="50"
                cy="50"
                r="44"
                stroke={color}
                pathLength="100"
                strokeLinecap="round"
                strokeDasharray={score !== undefined ? score + " 100" : "0 100"}
                transform="rotate(-90 50 50)"
              />
            </svg>
            <strong>
              {score === undefined ? "–" : Math.round(score)}
              <small>/ 100</small>
            </strong>
          </div>
          <div className="score-status">
            <b style={{ color }}>
              {pending ? (
                "Updating…"
              ) : !risk ? (
                "Unavailable"
              ) : count ? (
                <>
                  <TriangleAlert size={14} /> {count} weak zone{count > 1 ? "s" : ""}
                </>
              ) : (
                "No flagged zones"
              )}
            </b>
            <p>
              {risk
                ? risk.surge_assessed
                  ? "Assessed loads"
                  : "Wind-only score"
                : "Awaiting solver"}
              {risk?.risk_rating ? ` · ${risk.risk_rating}` : ""}
            </p>
            {fos !== null && fos !== undefined && (
              <p className="mt-1" style={{ color: fos < 1.5 ? "#ff927a" : "#7ee7d1" }}>
                Overturning FoS: {fmt(fos, 2)}
              </p>
            )}
          </div>
        </div>
      </section>

      <section className="panel grow">
        <h2>
          <SlidersHorizontal />
          Building design
        </h2>
        <div className="panel-body">
          <p className="hint">Educational estimates only. The score measures modelled capacity margins. Connections, foundations and structural safety remain unverified.</p>
          <h3>Custom mesh (STL / OBJ)</h3>
          {upload ? (
            <div className="upload-chip">
              <Box size={16} />
              <div className="min-w-0 grow">
                <b className="block truncate">{upload.name}</b>
                <small>{upload.format.toUpperCase()} · {(upload.sizeBytes / 1024).toFixed(1)} KB</small>
              </div>
              <button
                className="icon"
                aria-label="Remove uploaded mesh"
                onClick={() => {
                  onUpload(null);
                  setUploadError("");
                  if (fileRef.current) fileRef.current.value = "";
                }}
              >
                <X size={15} />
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
              <UploadCloud size={18} />
              <span>Upload STL or OBJ mesh</span>
              <small>Closed Z-up solid · metres · max 1.4 MB</small>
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
              <hr />
              <h3>Dimensions</h3>
              <div className="controls compact">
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
                  label="Height (eaves)"
                  min={3}
                  max={100}
                  value={value.height}
                  unit=" m"
                  change={(height) => set({ height })}
                />
              </div>

              <hr />
              <h3>Aerodynamic shaping</h3>
              <div className="controls compact">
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
                  <span className="mini-label">Roof geometry</span>
                  <div className="segmented four" role="group" aria-label="Roof geometry">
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
                  label="Stilt height"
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
                      label="Stilt count"
                      min={4}
                      max={16}
                      step={2}
                      value={value.stilt_count}
                      change={(stilt_count) => set({ stilt_count })}
                    />
                  </>
                )}
              </div>
            </>
          )}

          <hr />
          <h3>Envelope materials</h3>
          <div className="grid gap-2.5">
            <label className="select-field">
              <span>Glass facade</span>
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
              <span>Roof system</span>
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
          </div>

          <hr />
          <div className="grid gap-2.5">
            <label className="capacity">
              Base shear capacity
              <span>
                <input
                  type="number"
                  min="1"
                  step="any"
                  placeholder="Optional"
                  value={capacity}
                  onChange={(e) => setCapacity(e.target.value)}
                />{" "}
                kN
              </span>
            </label>
            <label className="capacity">
              Dead load (FoS)
              <span>
                <input
                  type="number"
                  min="1"
                  step="any"
                  placeholder="Optional"
                  value={value.dead_load_kpa ?? ""}
                  onChange={(e) => {
                    const raw = e.currentTarget.value;
                    set({ dead_load_kpa: raw && Number(raw) > 0 ? Number(raw) : null });
                  }}
                />{" "}
                kPa
              </span>
            </label>
          </div>
          <p className="hint">
            {!capacity
              ? "Add capacity to assess surge risk."
              : Number(capacity) < 1
                ? "Enter at least 1 kN."
                : "Surge load included in the score."}
          </p>
        </div>
      </section>
    </div>
  );
}
