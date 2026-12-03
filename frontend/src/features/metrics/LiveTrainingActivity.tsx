import { useEffect, useRef, useState } from "react";
import { getTrainingActivity } from "../../api";
import type { TrainingActivityRun } from "../../types";
import { formatMetric } from "../../components/ExperimentTable";
import "./live-training-activity.css";

function elapsedLabel(run: TrainingActivityRun, now: number) {
  const start = Date.parse(run.started_at);
  const seconds = Math.max(0, Math.floor(((run.duration_seconds != null && run.status !== "running")
    ? run.duration_seconds * 1000 : now - start) / 1000));
  return seconds < 60 ? `${seconds}s` : `${Math.floor(seconds / 60)}m ${seconds % 60}s`;
}

function metricItems(metrics: Record<string, number | undefined>) {
  return Object.entries(metrics).filter(([, value]) => typeof value === "number" && Number.isFinite(value));
}

export default function LiveTrainingActivity({ onRunCompleted }: { onRunCompleted?: () => void }) {
  const [runs, setRuns] = useState<TrainingActivityRun[]>([]);
  const [connection, setConnection] = useState<"connecting" | "connected" | "reconnecting">("connecting");
  const [now, setNow] = useState(Date.now());
  const activeIds = useRef(new Set<string>());

  useEffect(() => {
    const controller = new AbortController();
    let timer: number | undefined;
    let disposed = false;

    const poll = async () => {
      try {
        const snapshot = await getTrainingActivity(controller.signal);
        if (disposed) return;
        const nextRuns = snapshot.runs ?? [];
        let completedPreviouslyActive = false;
        for (const run of nextRuns) {
          if (run.status === "running") activeIds.current.add(run.id);
          else if (activeIds.current.delete(run.id) && run.status === "completed") completedPreviouslyActive = true;
        }
        setRuns(nextRuns);
        setConnection("connected");
        setNow(Date.now());
        if (completedPreviouslyActive) onRunCompleted?.();
        timer = window.setTimeout(poll, Math.max(1000, snapshot.refresh_interval_ms || 1500));
      } catch {
        if (disposed || controller.signal.aborted) return;
        setConnection("reconnecting");
        timer = window.setTimeout(poll, 4000);
      }
    };

    void poll();
    return () => {
      disposed = true;
      controller.abort();
      if (timer !== undefined) window.clearTimeout(timer);
    };
  }, [onRunCompleted]);

  const activeCount = runs.filter(run => run.status === "running").length;
  const statusLabel = connection === "reconnecting" ? "Reconnecting" : activeCount ? `${activeCount} run${activeCount === 1 ? "" : "s"} live` : "Live updates on";

  return <section className="live-training-panel" aria-labelledby="live-training-title" aria-live="polite">
    <header className="live-training-heading">
      <div>
        <p className="eyebrow">LIVE TRAINING</p>
        <h2 id="live-training-title">Training activity</h2>
        <p>See active model runs as they prepare data, train, and measure validation and holdout scores.</p>
      </div>
      <span className={`live-training-status ${connection}`}><i aria-hidden="true" />{statusLabel}</span>
    </header>
    {connection === "reconnecting" && <p className="live-training-note" role="status">Live activity could not be reached. Retrying automatically.</p>}
    {!runs.length && connection !== "reconnecting" && <div className="live-training-empty">No recent training activity. Start or tune a model to see its progress here.</div>}
    <div className="live-training-list">
      {runs.slice(0, 5).map(run => {
        const validation = metricItems(run.validation_metrics ?? {});
        const holdout = metricItems(run.test_metrics ?? {});
        return <article className="live-training-run" key={run.id}>
          <div className="live-training-run-heading">
            <div><strong>{run.model_name}</strong>{run.dataset_name && <span> · {run.dataset_name}</span>}</div>
            <span className={`live-training-tag ${run.status}`}>{run.status === "running" ? "Training" : run.status === "completed" ? "Completed" : "Failed"}</span>
          </div>
          <p className="live-training-phase">{run.phase} <span>· {elapsedLabel(run, now)}</span></p>
          {run.status === "running" && <div className="live-training-progress" role="progressbar" aria-label={`${run.model_name} training is in progress`}><span /></div>}
          {(validation.length > 0 || holdout.length > 0) && <div className="live-training-metrics">
            {validation.length > 0 && <div><small>Validation</small>{validation.map(([name, value]) => <span key={`validation-${name}`}>{name.replaceAll("_", " ")} <b>{formatMetric(value, name)}</b></span>)}</div>}
            {holdout.length > 0 && <div><small>Holdout</small>{holdout.map(([name, value]) => <span key={`holdout-${name}`}>{name.replaceAll("_", " ")} <b>{formatMetric(value, name)}</b></span>)}</div>}
          </div>}
        </article>;
      })}
    </div>
  </section>;
}
