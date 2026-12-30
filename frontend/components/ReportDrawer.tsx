import { useEffect, useRef, useState } from "react";
import { Download, X } from "lucide-react";
import { fetchBackendReport } from "@/lib/api";
import { fmt, metrics, type RequestBody, type Result } from "@/lib/model";

type Props = {
  input: RequestBody;
  angle: number;
  result: Result;
  close: () => void;
};

const escape = (s: string) =>
  s.replaceAll("&", "&amp;").replaceAll("<", "&lt;").replaceAll(">", "&gt;");

function download(name: string, type: string, text: string) {
  const url = URL.createObjectURL(new Blob([text], { type }));
  const link = document.createElement("a");
  link.href = url;
  link.download = "galeform-report." + name;
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export default function ReportDrawer({ input, angle, result, close }: Props) {
  const ref = useRef<HTMLDialogElement>(null);
  const [exporting, setExporting] = useState<string | null>(null);
  const [exportError, setExportError] = useState("");

  useEffect(() => {
    const dialog = ref.current!;
    dialog.showModal();
    return () => dialog.close();
  }, []);

  const { risk, surge, wind } = result;
  const derived = metrics(result);
  const summary = risk.structural_summary;
  const rows: Array<[string, string]> = [
    ["Screening index", `${fmt(risk.resilience_score, 1)} / 100`],
    ["Peak roof uplift", `${fmt(derived.roof_uplift_kpa, 2)} kPa`],
    ["Windward glazing breach", wind.breached ? "Yes" : "No"],
    ["Wind base shear", `${fmt(summary?.wind_base_shear_kn ?? wind.base_shear_kn ?? 0, 0)} kN`],
    ["Surge base shear", `${fmt(surge.base_shear_kn, 0)} kN`],
    ["Combined base shear", `${fmt(derived.combined_base_shear_kn, 0)} kN`],
    ["Wind overturning moment", `${fmt(derived.wind_moment_kn_m, 0)} kN·m`],
    ["Surge overturning moment", `${fmt(derived.surge_moment_kn_m, 0)} kN·m`],
    ["Combined overturning moment", `${fmt(derived.combined_moment_kn_m, 0)} kN·m`],
    ["Breaking wave slam", `${fmt(surge.breaking_wave_kn ?? 0, 0)} kN`],
    ["Debris impact", `${fmt(surge.debris_impact_kn ?? 0, 0)} kN`],
    ["Buoyancy uplift", `${fmt(surge.buoyancy_kn ?? 0, 0)} kN`],
    ["Peak surge depth", `${fmt(surge.grid.max_depth_m, 2)} m`],
    ["Wind speed / azimuth", `${fmt(input.wind.speed_m_s * 3.6, 0)} km/h @ ${fmt(wind.angle_deg ?? angle, 0)}°`],
    ["Surge direction", fmt(surge.angle_deg ?? angle, 0) + "°"],
    ["Wind code basis", (wind.standard ?? input.wind.standard).toUpperCase()],
  ];
  if (summary?.overturning_safety_factor !== null && summary?.overturning_safety_factor !== undefined) {
    rows.splice(9, 0, ["Overturning FoS", fmt(summary.overturning_safety_factor, 2)]);
  }

  const zones = risk.critical_zones.map((zone) => [
    zone.zone.replaceAll("_", " "),
    `${zone.severity} · ${fmt(zone.utilization * 100, 0)}%`,
  ]);
  if (!zones.length) zones.push(["No assessed limits exceeded", ""]);

  const windDiag = wind.solver_diagnostics;
  const surgeDiag = surge.grid.solver_diagnostics;
  const recs = risk.recommendations ?? [];
  const warnings = [...risk.warnings];

  async function save(format: "json" | "markdown" | "csv" | "html") {
    setExportError("");
    setExporting(format);
    try {
      if (format === "html") {
        const generated_at = new Date().toISOString();
        const table = (data: string[][]) =>
          "<table>" +
          data.map(([k, v]) => "<tr><th>" + escape(k) + "</th><td>" + escape(v) + "</td></tr>").join("") +
          "</table>";
        download(
          "html",
          "text/html",
          `<!doctype html><html lang="en"><meta charset="utf-8">
          <meta name="viewport" content="width=device-width, initial-scale=1"><title>Galeform Engineering Report</title>
          <style>body{font:15px/1.55 system-ui;color:#111827;margin:5% auto;max-width:780px;padding:16px}
          h2{color:#1d4ed8;margin-top:26px;font-size:15px;text-transform:uppercase;letter-spacing:.05em}
          table{border-collapse:collapse;width:100%}td,th{padding:8px 0;border-bottom:1px solid #d4dae3}
          th{text-align:left;text-transform:capitalize;color:#4b5563}td{text-align:right;font-family:monospace}</style>
          <h1>Galeform — Structural Screening Report</h1><time>${generated_at}</time>${table(rows)}
          <h2>Limit Exceedances</h2>${table(zones)}
          <h2>Surface Pressures</h2>${table(wind.surfaces.map((s) => [s.zone.replaceAll("_", " "), `${s.cp >= 0 ? "+" : ""}${fmt(s.cp, 2)} Cp · ${fmt(s.pressure_kpa, 2)} kPa`]))}
          ${recs.length ? "<h2>Mitigation Notes</h2><ul>" + recs.map((r) => "<li>" + escape(r) + "</li>").join("") + "</ul>" : ""}
          ${warnings.map((w) => "<p>" + escape(w) + "</p>").join("")}</html>`,
        );
        return;
      }
      const text = await fetchBackendReport(input, format);
      const ext = format === "markdown" ? "md" : format;
      const mime =
        format === "json"
          ? "application/json"
          : format === "csv"
            ? "text/csv"
            : "text/markdown";
      download(ext, mime, text);
    } catch {
      if (format === "json") {
        download(
          "json",
          "application/json",
          JSON.stringify({ generated_at: new Date().toISOString(), input, derived, result }, null, 2),
        );
      } else {
        setExportError(`Could not generate ${format.toUpperCase()} report from API.`);
      }
    } finally {
      setExporting(null);
    }
  }

  return (
    <dialog
      ref={ref}
      aria-labelledby="report-title"
      onCancel={close}
      onClick={(e) => {
        if (e.target === ref.current) close();
      }}
    >
      <div className="drawer">
        <div className="flex items-center justify-between pb-3 border-b border-slate-200">
          <h2 id="report-title">Engineering Report</h2>
          <button className="btn-icon" aria-label="Close report" onClick={close}>
            <X size={15} />
          </button>
        </div>

        <dl>
          {rows.map(([label, value]) => (
            <div key={label}>
              <dt>{label}</dt>
              <dd>{value}</dd>
            </div>
          ))}
        </dl>

        <h3>Limit Exceedances</h3>
        <dl>
          {zones.map(([label, value]) => (
            <div key={label}>
              <dt className="capitalize">{label}</dt>
              <dd>{value}</dd>
            </div>
          ))}
        </dl>

        {(windDiag || surgeDiag) && (
          <>
            <h3>Solver Diagnostics</h3>
            <dl>
              {windDiag && (
                <div>
                  <dt>Wind ({windDiag.method})</dt>
                  <dd>
                    {windDiag.iterations} it · res {windDiag.relative_residual.toExponential(1)}
                  </dd>
                </div>
              )}
              {surgeDiag && (
                <div>
                  <dt>Surge ({surgeDiag.method})</dt>
                  <dd>
                    {surgeDiag.steps} steps · {surgeDiag.stable ? "stable" : "unstable"} · mass{" "}
                    {fmt(surgeDiag.mass_ratio, 3)}
                  </dd>
                </div>
              )}
            </dl>
          </>
        )}

        {recs.length > 0 && (
          <>
            <h3>Mitigation Notes</h3>
            <ul className="rec-list">
              {recs.map((r) => (
                <li key={r}>{r}</li>
              ))}
            </ul>
          </>
        )}

        {warnings.map((w) => (
          <p key={w} className="hint mt-2">
            {w}
          </p>
        ))}
        {exportError && <p className="field-error mt-2">{exportError}</p>}

        <div className="grid grid-cols-4 gap-2 mt-5">
          {(
            [
              ["json", "JSON"],
              ["markdown", "MD"],
              ["csv", "CSV"],
              ["html", "HTML"],
            ] as const
          ).map(([fmtKey, label]) => (
            <button
              className="btn"
              key={fmtKey}
              disabled={exporting !== null}
              onClick={() => void save(fmtKey)}
            >
              <Download size={13} />
              {exporting === fmtKey ? "…" : label}
            </button>
          ))}
        </div>
      </div>
    </dialog>
  );
}
