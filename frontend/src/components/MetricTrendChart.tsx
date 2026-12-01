import { useMemo, useState } from "react";
import type { ExperimentRun, MetricName } from "../types";
import { formatDate, formatMetric } from "./ExperimentTable";

const metrics: { key: MetricName; label: string; color: string }[] = [
  { key: "accuracy", label: "Accuracy", color: "#5b8def" },
  { key: "precision", label: "Precision", color: "#a779e9" },
  { key: "recall", label: "Recall", color: "#e4a73b" },
  { key: "f1_score", label: "F1 score", color: "#30b78a" },
  { key: "roc_auc", label: "ROC-AUC", color: "#db7290" },
];

export default function MetricTrendChart({ experiments }: { experiments: ExperimentRun[] }) {
  const [metric, setMetric] = useState<MetricName>("accuracy");
  const selectedMetric = metrics.find((item) => item.key === metric)!;
  const rows = useMemo(() => [...experiments]
    .filter((run) => Number.isFinite(run.test_metrics?.[metric]))
    .sort((a, b) => Date.parse(a.created_at) - Date.parse(b.created_at))
    .slice(-12), [experiments, metric]);
  if (!rows.length) return <div className="chart-empty">No saved holdout test scores for {selectedMetric.label} yet. Run an experiment to start its history.</div>;

  const x = (index: number) => (rows.length === 1 ? 400 : 54 + (index * 690) / (rows.length - 1));
  const y = (value: number) => 172 - Math.max(0, Math.min(1, value)) * 142;
  const values = rows.map((run) => run.test_metrics?.[metric] ?? 0);
  const average = values.reduce((sum, value) => sum + value, 0) / values.length;
  const best = Math.max(...values);
  const d = values.map((value, index) => `${index === 0 ? "M" : "L"} ${x(index)} ${y(value)}`).join(" ");
  return (
    <div className="chart-wrap">
      <div className="metric-chart-controls">
        <label>Trend metric <select value={metric} onChange={(event) => setMetric(event.target.value as MetricName)}>{metrics.map((item) => <option key={item.key} value={item.key}>{item.label}</option>)}</select></label>
        <span>Mean {formatMetric(average)} <b>·</b> Best {formatMetric(best)}</span>
      </div>
      <div className="chart-legend"><span><i style={{ background: selectedMetric.color }} />{selectedMetric.label} · holdout test</span></div>
      <svg className="metric-chart" viewBox="0 0 790 218" role="img" aria-label={`${selectedMetric.label} holdout test score over experiment history`}>
        {[0, 0.5, 1].map((tick) => <g key={tick}><line x1="52" x2="750" y1={y(tick)} y2={y(tick)} className="chart-gridline" /><text x="2" y={y(tick) + 4} className="chart-axis-label">{Math.round(tick * 100)}%</text></g>)}
        <path d={d} fill="none" stroke={selectedMetric.color} strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round" />
        {rows.map((run, index) => <circle key={run.id} cx={x(index)} cy={y(values[index])} r="4" fill="white" stroke={selectedMetric.color} strokeWidth="2.5"><title>{run.model_name} · {selectedMetric.label}: {formatMetric(values[index])}</title></circle>)}
        <text x="52" y="205" className="chart-axis-label">{formatDate(rows[0].created_at)}</text>
        <text x="750" y="205" textAnchor="end" className="chart-axis-label">{formatDate(rows[rows.length - 1].created_at)}</text>
      </svg>
    </div>
  );
}
