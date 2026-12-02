import type { ExperimentRun } from "../types";
import { StatusTag } from "./ui";

const labels: Record<string, string> = {accuracy: 'Accuracy', precision: 'Precision', recall: 'Recall',
  f1_score: 'F1 score', roc_auc: 'ROC-AUC', r2_score: 'R-squared'};
const rateMetrics = new Set(['accuracy', 'precision', 'recall', 'f1_score', 'roc_auc', 'balanced_accuracy_score']);

export function metricLabel(key: string) {
  return Object.hasOwn(labels, key) ? labels[key] : key.replace(/_/g, ' ').replace(/^./, letter => letter.toUpperCase());
}

// The legacy experiment API defines metrics as holdout data. Script runs expose test_metrics.
export const holdoutScores = (run: ExperimentRun) => run.test_metrics ?? run.metrics ?? {};
export function availableMetrics(runs: ExperimentRun[], read = holdoutScores) {
  return [...new Set(runs.flatMap(run => Object.keys(read(run)).filter(key => Number.isFinite(read(run)[key]))))]
    .map(key => ({key, label: metricLabel(key)}));
}

export function formatMetric(value?: number, key?: string) {
  if (value === undefined || !Number.isFinite(value)) return "-";
  return (key ? rateMetrics.has(key) : value >= 0 && value <= 1)
    ? `${(value * 100).toFixed(1)}%` : String(Number(value.toPrecision(6)));
}

export function formatDate(value: string) {
  const date = new Date(value);
  return Number.isNaN(date.getTime())
    ? value
    : new Intl.DateTimeFormat(undefined, { dateStyle: "medium" }).format(date);
}

export default function ExperimentTable({
  experiments,
  selectable = false,
  showConfiguration = true,
  selectedIds = [],
  onSelect,
}: {
  experiments: ExperimentRun[];
  selectable?: boolean;
  showConfiguration?: boolean;
  selectedIds?: string[];
  onSelect?: (id: string) => void;
}) {
  const columns = availableMetrics(experiments);
  return (
    <div className="table-scroll"><table className="data-table">
      <thead><tr>{selectable && <th>Compare</th>}<th>Experiment</th>{showConfiguration && <th>Configuration</th>}<th>Date</th><th>Status</th>{columns.map((column) => <th key={column.key}>{column.label}</th>)}</tr></thead>
      <tbody>{experiments.map((run) => (
        <tr key={run.id}>
          {selectable && <td><input type="checkbox" aria-label={`Compare ${run.id}`} checked={selectedIds.includes(run.id)} onChange={() => onSelect?.(run.id)} /></td>}
          <td><strong>{run.model_name}</strong><small className="muted-cell">{run.id}</small>{run.dataset_name && <small className="muted-cell">{run.dataset_name}</small>}{run.source && <small className="muted-cell">{run.source === "AI_RERUN" ? "AI rerun" : "Manual run"}</small>}</td>
          {showConfiguration && <td className="config-cell">{Object.entries(run.hyperparameters ?? {}).length ? Object.entries(run.hyperparameters).map(([key, value]) => `${key}=${typeof value === "object" ? JSON.stringify(value) : String(value)}`).join(" · ") : "—"}</td>}
          <td>{formatDate(run.created_at)}</td>
          <td><StatusTag status={run.status ?? (run.metrics ? "completed" : "queued")} /></td>
          {columns.map((column) => <td key={column.key}>{formatMetric(holdoutScores(run)[column.key], column.key)}</td>)}
        </tr>
      ))}</tbody>
    </table></div>
  );
}
