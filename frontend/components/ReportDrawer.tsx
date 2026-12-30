import { useEffect, useRef } from "react";
import { Download, X } from "lucide-react";
import { fmt, metrics, type RequestBody, type Result } from "@/lib/model";

type Props = { input: RequestBody; angle: number; result: Result; close: () => void };
const escape = (s: string) => s.replaceAll("&", "&amp;").replaceAll("<", "&lt;").replaceAll(">", "&gt;");
const note = "Estimated surge overturning moment at grade uses drag and hydrostatic lever arms. " +
  "Wind moment, waves and debris are excluded. Angle rotates the view only. Screening estimates only.";

function download(name: string, type: string, text: string) {
  const url = URL.createObjectURL(new Blob([text], { type }));
  const link = document.createElement("a");
  link.href = url;
  link.download = "galeform-report." + name;
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export default function ReportDrawer({input, angle, result, close}: Props) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const dialog = ref.current!;
    dialog.showModal();
    return () => dialog.close();
  }, []);
  const { risk, surge, wind } = result;
  const derived = metrics(input, result);
  const rows = [
    ["Resilience score", fmt(risk.resilience_score) + " / 100"],
    ["Peak roof uplift", fmt(derived.roof_uplift_kpa, 2) + " kPa"],
    ["Est. surge overturning moment", fmt(derived.estimated_surge_moment_kn_m) + " kN·m"],
    ["Base shear", fmt(surge.base_shear_kn) + " kN"],
    ["Maximum water depth", fmt(surge.grid.max_depth_m, 2) + " m"],
    ["Windward breach", wind.breached ? "Yes" : "No"],
    ["Wind speed", fmt(input.wind.speed_m_s * 3.6, 0) + " km/h"],
    ["Scene bearing", angle + "°"],
  ];
  const zones = risk.critical_zones.map(zone => [
    zone.zone.replaceAll("_", " "), zone.severity + " · " + fmt(zone.utilization*100) + "% of capacity",
  ]);
  if (!zones.length) zones.push(["No assessed limits exceeded", ""]);
  const warnings = [...risk.warnings, note];

  function save(format: "html" | "json") {
    const generated_at = new Date().toISOString();
    if (format === "json") {
      download("json","application/json",JSON.stringify({
        generated_at, input, scene_bearing_deg: angle, derived, result, notes: warnings,
      }, null, 2));
      return;
    }
    const table = (data: string[][]) => "<table>" + data.map(([k,v]) =>
      "<tr><th>" + escape(k) + "</th><td>" + escape(v) + "</td></tr>").join("") + "</table>";
    download("html","text/html",`<!doctype html><html lang="en"><meta charset="utf-8">
      <meta name="viewport" content="width=device-width, initial-scale=1"><title>Galeform report</title>
      <style>body{font:16px/1.55 system-ui;color:#152637;margin:5% auto;max-width:760px;padding:16px}
      h2{color:#137567}table{border-collapse:collapse;width:100%}td,th{padding:10px 0;border-bottom:1px solid #cad6df}
      th{text-align:left;text-transform:capitalize}td{text-align:right}pre{white-space:pre-wrap;overflow-wrap:anywhere}</style>
      <h1>Galeform · Simulation report</h1><time>${generated_at}</time>${table(rows)}
      <h2>Weak zones</h2>${table(zones)}${warnings.map(w => "<p>"+escape(w)+"</p>").join("")}
      <h2>Surface pressures</h2>${table(wind.surfaces.map(s => [s.zone.replaceAll("_"," "),fmt(s.pressure_kpa,3)+" kPa"]))}
      <h2>Model inputs</h2><pre>${escape(JSON.stringify(input,null,2))}</pre></html>`);
  }

  return <dialog ref={ref} aria-labelledby="report-title" onCancel={close}
    onClick={e => { if(e.target === ref.current) close(); }}>
    <div className="drawer">
      <div className="flex items-center justify-between"><h2 id="report-title">Simulation report</h2>
        <button className="icon" aria-label="Close report" onClick={close}><X/></button></div>
      <dl>{rows.map(([label, value]) => <div key={label}><dt>{label}</dt><dd>{value}</dd></div>)}</dl>
      <h3>Weak zones</h3>
      <dl>{zones.map(([label, value]) => <div key={label}><dt className="capitalize">{label}</dt><dd>{value}</dd></div>)}</dl>
      {warnings.map(w => <p key={w}>{w}</p>)}
      <div className="flex gap-3 mt-6">{(["json","html"] as const).map(ext =>
        <button className="outline-btn grow" key={ext} onClick={() => save(ext)}>
          <Download size={16}/>{ext.toUpperCase()}</button>)}</div>
    </div>
  </dialog>;
}
