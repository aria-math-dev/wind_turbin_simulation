"use client";

import { useEffect, useState } from "react";
import { BookmarkPlus, Trash2, ArrowUpRight, RefreshCw, AlertCircle } from "lucide-react";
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
      setError("History API unavailable. Ensure backend is running.");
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
      await saveSimulation(currentInput, label.trim() || `Run ${new Date().toLocaleTimeString()}`);
      setLabel("");
      await refresh();
    } catch {
      setError("Could not save simulation to backend history.");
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
        setError("This older upload has no saved geometry. Reopen the original file in Studio.");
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
    <section className="dashboard-wrap">
      <div className="dashboard-head">
        <div>
          <h2>Simulation History (SQLite Store)</h2>
          <p className="hint">{currentInput.mesh ? "Mesh files are never saved. Export a report from Studio." : "Save parametric runs, filter by terrain or reopen a design in Studio."}</p>
        </div>
        <div className="flex items-center gap-2 flex-wrap">
          <input
            type="text"
            className="text-input"
            placeholder="Snapshot label…"
            value={label}
            onChange={(e) => setLabel(e.target.value)}
          />
          <button className="primary" disabled={busy || !!currentInput.mesh} onClick={() => void handleSave()}>
            <BookmarkPlus size={15} /> Save current run
          </button>
          <select
            className="mini-select"
            value={terrainFilter}
            onChange={(e) => setTerrainFilter(e.currentTarget.value)}
          >
            <option value="">All terrains</option>
            <option value="coastal">Coastal</option>
            <option value="open">Open</option>
            <option value="urban">Urban</option>
          </select>
          <button className="outline-btn" disabled={busy} onClick={() => void refresh()}>
            <RefreshCw size={14} className={busy ? "animate-spin" : ""} /> Refresh
          </button>
        </div>
      </div>

      {error && (
        <div className="panel p-4 mb-4 flex items-center gap-2 text-amber-200">
          <AlertCircle size={17} />
          <span>{error}</span>
        </div>
      )}

      <div className="panel p-5">
        {!items.length ? (
          <p className="hint py-10 text-center">
            No saved simulations yet. Click &ldquo;Save current run&rdquo; to store a snapshot.
          </p>
        ) : (
          <div className="compare-table-wrap">
            <table className="compare-table">
              <thead>
                <tr>
                  <th>Label</th>
                  <th>Hazard</th>
                  <th>Score</th>
                  <th>Suction</th>
                  <th>Combined Moment</th>
                  <th>Actions</th>
                </tr>
              </thead>
              <tbody>
                {items.map((item) => (
                  <tr key={item.simulation_id}>
                    <td>
                      <b>{item.label || item.simulation_id.slice(0, 8)}</b>
                      <small className="block muted-sm">
                        {new Date(item.created_at).toLocaleString()}
                      </small>
                    </td>
                    <td>
                      {fmt(item.wind_speed_m_s * 3.6, 0)} km/h @ {fmt(item.wind_angle_deg, 0)}° ·{" "}
                      {item.terrain} · {fmt(item.surge_depth_m, 1)} m surge
                    </td>
                    <td>
                      <b>{fmt(item.resilience_score, 1)}</b>
                      <small className="block muted-sm">{item.breached ? "Breached" : item.risk_rating}</small>
                    </td>
                    <td>{fmt(item.peak_suction_kpa, 2)} kPa</td>
                    <td>{fmt(item.combined_moment_kn_m, 0)} kN·m</td>
                    <td>
                      <div className="flex gap-2">
                        <button
                          className="outline-btn mini"
                          onClick={() => void handleLoad(item.simulation_id)}
                        >
                          <ArrowUpRight size={14} /> Load
                        </button>
                        <button
                          className="icon"
                          aria-label="Delete simulation"
                          onClick={() => void handleDelete(item.simulation_id)}
                        >
                          <Trash2 size={14} />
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
