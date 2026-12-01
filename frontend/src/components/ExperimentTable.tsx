import type { ExperimentRun, MetricName } from "../types";
import { StatusTag } from "./ui";

const columns: { key: MetricName; label: string }[] = [
  { key: "accuracy", label: "Accuracy" },
  { key: "precision", label: "Precision" },
  { key: "recall", label: "Recall" },
  { key: "f1_score", label: "F1 score" },
  { key: "roc_auc", label: "ROC-AUC" },
];

export function formatMetric(value?: number) {
  if (value === undefined || !Number.isFinite(value)) return "—";
  return value >= 0 && value <= 1 ? `${(value * 100).toFixed(1)}%` : String(value);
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
  selectedIds = [],
  onSelect,
}: {
  experiments: ExperimentRun[];
  selectable?: boolean;
  selectedIds?: string[];
  onSelect?: (id: string) => void;
}) {
  return (
    <div className="table-scroll"><table className="data-table">
      <thead><tr>{selectable && <th>Compare</th>}<th>Experiment</th><th>Configuration</th><th>Date</th><th>Status</th>{columns.map((column) => <th key={column.key}>{column.label}</th>)}</tr></thead>
      <tbody>{experiments.map((run) => (
        <tr key={run.id}>
          {selectable && <td><input type="checkbox" aria-label={`Compare ${run.id}`} checked={selectedIds.includes(run.id)} onChange={() => onSelect?.(run.id)} /></td>}
          <td><strong>{run.model_name}</strong><small className="muted-cell">{run.id}</small>{run.dataset_name && <small className="muted-cell">{run.dataset_name}</small>}</td>
          <td className="config-cell">{Object.entries(run.hyperparameters ?? {}).length ? Object.entries(run.hyperparameters).map(([key, value]) => `${key}=${String(value)}`).join(" · ") : "—"}</td>
          <td>{formatDate(run.created_at)}</td>
          <td><StatusTag status={run.status ?? (run.metrics ? "completed" : "queued")} /></td>
          {columns.map((column) => <td key={column.key}>{formatMetric(run.metrics?.[column.key])}</td>)}
        </tr>
      ))}</tbody>
    </table></div>
  );
}
