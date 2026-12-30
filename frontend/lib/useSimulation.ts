import { useEffect, useState } from "react";
import type { RequestBody, Result } from "./model";

export function useSimulation(input: RequestBody) {
  const body = JSON.stringify(input);
  const [attempt, retry] = useState(0);
  const [last, setLast] = useState<{ key: string; result: Result }>();
  const [failed, setFailed] = useState("");
  const key = attempt + body;

  useEffect(() => {
    const controller = new AbortController();
    let active = true;
    const timeout = setTimeout(() => controller.abort(), 15000);
    const timer = setTimeout(async () => {
      try {
        const response = await fetch("/api/simulate", {
          method: "POST", body, signal: controller.signal,
          headers: { "Content-Type": "application/json" },
        });
        if (!response.ok) throw new Error();
        const result: Result = await response.json();
        if (!Number.isFinite(result.risk.resilience_score) || !result.wind.surfaces.length ||
            !Number.isFinite(result.surge.base_shear_kn)) throw new Error();
        if (active) { setLast({ key, result }); setFailed(""); }
      } catch {
        if (active) setFailed(key);
      } finally { clearTimeout(timeout); }
    }, 160);
    return () => { active = false; controller.abort(); clearTimeout(timer); clearTimeout(timeout); };
  }, [key, body]);
  const error = failed === key;
  return { result: error ? undefined : last?.result, pending: !error && last?.key !== key,
    error, retry: () => retry(a => a + 1) };
}
