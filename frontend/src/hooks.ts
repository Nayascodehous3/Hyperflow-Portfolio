import { useCallback, useEffect, useState } from "react";
import { getExperiments } from "./api";
import type { ExperimentRun, ResourceStatus } from "./types";

export function useExperiments() {
  const [experiments, setExperiments] = useState<ExperimentRun[]>([]);
  const [status, setStatus] = useState<ResourceStatus>("loading");
  const [error, setError] = useState("");

  const refresh = useCallback(async (signal?: AbortSignal) => {
    setStatus("loading");
    setError("");
    try {
      const items = await getExperiments(signal);
      setExperiments([...items].sort((a, b) => Date.parse(b.created_at) - Date.parse(a.created_at)));
      setStatus("ready");
    } catch (cause) {
      if (signal?.aborted) return;
      setError(cause instanceof Error ? cause.message : "Could not load experiment results.");
      setStatus("error");
    }
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    void refresh(controller.signal);
    return () => controller.abort();
  }, [refresh]);

  return { experiments, status, error, refresh };
}
