import { useState } from "react";
import { trendGroups } from "../features/metrics/trendGroups";
import type { ExperimentRun } from "../types";
import { availableMetrics, formatDate, formatMetric, holdoutScores } from "./ExperimentTable";

export default function MetricTrendChart({ experiments }: { experiments: ExperimentRun[] }) {
  const [metric, setMetric] = useState("accuracy");
  const [groupKey, setGroupKey] = useState("");
  const groups = trendGroups(experiments);
  const group = groups.find(item => item.key === groupKey) ?? groups[0];
  const metrics = availableMetrics(group?.runs ?? []);
  const picker = groups.length > 0 && <label>Model / Dataset
    <select value={group?.key ?? ""} onChange={event => setGroupKey(event.target.value)}>
      {groups.map(item => <option key={item.key} value={item.key}>{item.label}</option>)}
    </select>
  </label>;
  const selectedMetric = metrics.find(item => item.key === metric) ?? metrics[0];
  if (!selectedMetric) return <div className="chart-wrap">
    <div className="metric-chart-controls">{picker}</div>
    <div className="chart-empty">No saved holdout test scores for this selection.</div>
  </div>;
  const key = selectedMetric.key;
  const rows = (group?.runs ?? []).flatMap(run => {
    const score = holdoutScores(run)[key];
    return score !== undefined && Number.isFinite(score) ? [{...run, score}] : [];
  }).sort((a, b) => Date.parse(a.created_at) - Date.parse(b.created_at)).slice(-12);
  const color = "#5b8def";
  const x = (index: number) => (rows.length === 1 ? 400 : 54 + (index * 690) / (rows.length - 1));
  const values = rows.map(run => run.score);
  const min = Math.min(0, ...values);
  const max = Math.max(...values);
  const high = max === min ? min + 1 : max;
  const y = (value: number) => 172 - ((value - min) / (high - min)) * 142;
  const average = values.reduce((sum, value) => sum + value, 0) / values.length;
  const d = values.map((value, index) => `${index === 0 ? "M" : "L"} ${x(index)} ${y(value)}`).join(" ");
  return (
    <div className="chart-wrap">
      <div className="metric-chart-controls">
        {picker}
        <label>Trend metric <select value={key} onChange={(event) => setMetric(event.target.value)}>{metrics.map((item) => <option key={item.key} value={item.key}>{item.label}</option>)}</select></label>
        <span>Mean {formatMetric(average,key)}</span>
      </div>
      <div className="chart-legend"><span><i style={{ background: color }} />{selectedMetric.label} · holdout test</span></div>
      <svg className="metric-chart" viewBox="0 0 790 218" role="img" aria-label={`${selectedMetric.label} holdout test score over experiment history`}>
        {[min, (min + high) / 2, high].map((tick) => <g key={tick}><line x1="52" x2="750" y1={y(tick)} y2={y(tick)} className="chart-gridline" /><text x="2" y={y(tick) + 4} className="chart-axis-label">{formatMetric(tick,key)}</text></g>)}
        <path d={d} fill="none" stroke={color} strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round" />
        {rows.map((run, index) => <circle key={run.id} cx={x(index)} cy={y(values[index])} r="4" fill="white" stroke={color} strokeWidth="2.5"><title>{run.model_name} · {selectedMetric.label}: {formatMetric(values[index],key)}</title></circle>)}
        <text x="52" y="205" className="chart-axis-label">{formatDate(rows[0].created_at)}</text>
        <text x="750" y="205" textAnchor="end" className="chart-axis-label">{formatDate(rows[rows.length - 1].created_at)}</text>
      </svg>
    </div>
  );
}
