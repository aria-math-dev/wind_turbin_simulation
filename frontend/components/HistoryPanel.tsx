"use client";

import { useEffect, useState } from "react";
import { Trash2, RefreshCw } from "lucide-react";
import {
  deleteSimulation,
  getSimulation,
  listSimulations,
  saveSimulation,
} from "@/lib/api";
import {
  fmt,
  type RequestBody,
  type SavedSimulationRecord,
  type SimulationSummary,
} from "@/lib/model";

type Props = {
  currentInput: RequestBody;
  onLoad: (record: SavedSimulationRecord) => void;
};

export default function HistoryPanel({ currentInput, onLoad }: Props) {
  const [items, setItems] = useState<SimulationSummary[]>([]);
  const [label, setLabel] = useState("");
  const [terrainFilter, setTerrainFilter] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function refresh() {
    setBusy(true);
    setError("");
    try {
      const res = await listSimulations({
        terrain: terrainFilter || undefined,
        limit: 50,
      });
      setItems(res.items);
    } catch {
      setError("History service unavailable. Verify the simulation API is reachable.");
    } finally {
      setBusy(false);
    }
  }

  useEffect(() => {
    void refresh();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [terrainFilter]);

  async function handleSave() {
    setBusy(true);
    setError("");
    try {
      await saveSimulation(currentInput, label.trim() || `Case ${new Date().toLocaleTimeString()}`);
      setLabel("");
      await refresh();
    } catch {
      setError("Could not store simulation snapshot.");
    } finally {
      setBusy(false);
    }
  }

  async function handleLoad(id: string) {
    setBusy(true);
    setError("");
    try {
      const rec = await getSimulation(id);
      if (!rec.request.building) {
        setError("This older upload has no saved geometry. Reopen the original file in the viewport.");
        return;
      }
      onLoad(rec);
    } catch {
      setError("Failed to load saved simulation.");
    } finally {
      setBusy(false);
    }
  }

  async function handleDelete(id: string) {
    setBusy(true);
    try {
      await deleteSimulation(id);
      await refresh();
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="page-shell">
      <div className="page-head">
        <div>
          <h1>Saved Load Cases</h1>
          <p className="hint mt-1">{currentInput.mesh ? "Mesh files are never saved. Export a report from the viewport." : "Save parametric designs, filter by exposure and reload a case."}</p>
        </div>
        <div className="flex items-center gap-2 flex-wrap">
          <input
            type="text"
            className="cad-input"
            placeholder="Case label…"
            value={label}
            onChange={(e) => setLabel(e.target.value)}
          />
          <button className="btn btn-primary" disabled={busy || !!currentInput.mesh} onClick={() => void handleSave()}>
            Save current case
          </button>
          <select
            className="cad-select"
            value={terrainFilter}
            onChange={(e) => setTerrainFilter(e.currentTarget.value)}
          >
            <option value="">All exposures</option>
            <option value="coastal">Coastal</option>
            <option value="open">Open</option>
            <option value="urban">Urban</option>
          </select>
          <button className="btn" disabled={busy} onClick={() => void refresh()}>
            <RefreshCw size={13} className={busy ? "animate-spin" : ""} />
            Refresh
          </button>
        </div>
      </div>

      {error && (
        <div className="card mb-4" style={{ borderColor: "#fca5a5", background: "#fef2f2", color: "#991b1b" }}>
          {error}
        </div>
      )}

      <div className="card">
        {!items.length ? (
          <p className="hint py-10 text-center">No saved load cases yet.</p>
        ) : (
          <div className="table-wrap">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Case</th>
                  <th>Boundary Conditions</th>
                  <th>Index</th>
                  <th>Suction</th>
                  <th>Combined Moment</th>
                  <th>Actions</th>
                </tr>
              </thead>
              <tbody>
                {items.map((item) => (
                  <tr key={item.simulation_id}>
                    <td>
                      <strong>{item.label || item.simulation_id.slice(0, 8)}</strong>
                      <div className="hint mono">{new Date(item.created_at).toLocaleString()}</div>
                    </td>
                    <td className="mono">
                      {fmt(item.wind_speed_m_s * 3.6, 0)} km/h @ {fmt(item.wind_angle_deg, 0)}° ·{" "}
                      {item.terrain} · {fmt(item.surge_depth_m, 1)} m
                    </td>
                    <td className="mono">
                      <strong>{fmt(item.resilience_score, 1)}</strong>
                      <div className="hint">{item.breached ? "Breached" : item.risk_rating}</div>
                    </td>
                    <td className="mono">{fmt(item.peak_suction_kpa, 2)} kPa</td>
                    <td className="mono">{fmt(item.combined_moment_kn_m, 0)} kN·m</td>
                    <td>
                      <div className="flex gap-1.5">
                        <button className="btn" onClick={() => void handleLoad(item.simulation_id)}>
                          Load
                        </button>
                        <button
                          className="btn-icon"
                          aria-label="Delete simulation"
                          onClick={() => void handleDelete(item.simulation_id)}
                        >
                          <Trash2 size={13} />
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </section>
  );
}
