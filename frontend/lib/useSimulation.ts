import { useEffect, useState } from "react";
import type { RequestBody, Result } from "./model";

export function useSimulation(input: RequestBody) {
  const body = JSON.stringify(input);
  const [attempt, retry] = useState(0);
  const [last, setLast] = useState<{ key: string; result: Result }>();
  const [failed, setFailed] = useState<{ key: string; message: string }>();
  const key = attempt + body;

  useEffect(() => {
    const controller = new AbortController();
    let active = true;
    const timeout = setTimeout(() => controller.abort(), 20000);
    const timer = setTimeout(async () => {
      try {
        const response = await fetch("/api/simulate", {
          method: "POST",
          body,
          signal: controller.signal,
          headers: { "Content-Type": "application/json" },
        });
        if (!response.ok) {
          let detail = "Simulation unavailable. Check the API.";
          try {
            const errJson = await response.json();
            if (typeof errJson?.detail === "string") detail = errJson.detail;
          } catch {
            // keep default message
          }
          throw new Error(detail);
        }
        const result: Result = await response.json();
        if (
          !Number.isFinite(result.risk.resilience_score) ||
          !result.wind.surfaces.length ||
          !Number.isFinite(result.surge.base_shear_kn)
        ) {
          throw new Error("Invalid solver response.");
        }
        if (active) {
          setLast({ key, result });
          setFailed(undefined);
        }
      } catch (err) {
        if (active) {
          setFailed({
            key,
            message: err instanceof Error && err.name !== "AbortError"
              ? err.message
              : "Simulation timed out. Check the API.",
          });
        }
      } finally {
        clearTimeout(timeout);
      }
    }, 180);
    return () => {
      active = false;
      controller.abort();
      clearTimeout(timer);
      clearTimeout(timeout);
    };
  }, [key, body]);

  const error = failed?.key === key;
  return {
    result: !error && last?.key === key ? last.result : undefined,
    pending: !error && last?.key !== key,
    error,
    errorMessage: error ? failed.message : "",
    retry: () => retry((a) => a + 1),
  };
}
