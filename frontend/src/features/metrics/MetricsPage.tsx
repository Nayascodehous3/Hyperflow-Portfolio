import { useMemo, useState } from "react";
import { Button, Input } from "@chakra-ui/react";
import { useExperiments } from "../../hooks";
import type { MetricName } from "../../types";
import ExperimentTable, { formatMetric } from "../../components/ExperimentTable";
import MetricTrendChart from "../../components/MetricTrendChart";
import { EmptyState, InlineNotice, LoadingState, MetricCard, PageHeader, Panel } from "../../components/ui";

const metricCards: { key: MetricName; title: string; note: string; icon: string }[] = [
  { key: "accuracy", title: "Accuracy", note: "Correct predictions overall", icon: "◎" },
  { key: "precision", title: "Precision", note: "Positive predictions that were right", icon: "⌖" },
  { key: "recall", title: "Recall", note: "Actual positives the model found", icon: "↗" },
  { key: "f1_score", title: "F1 score", note: "Balance of precision and recall", icon: "✳" },
  { key: "roc_auc", title: "ROC-AUC", note: "Ranking quality across class thresholds", icon: "⌁" },
];

export default function MetricsPage() {
  const { experiments, status, error, refresh } = useExperiments();
  const [selected, setSelected] = useState<string[]>([]);
  const [historySearch, setHistorySearch] = useState("");
  const latest = experiments.find((run) => Object.values(run.test_metrics ?? {}).some((value) => Number.isFinite(value)));
  const selectedRuns = experiments.filter((run) => selected.includes(run.id));
  const selectedDatasets = new Set(selectedRuns.map((run) => run.dataset_id ?? `${run.dataset_source ?? ""}:${run.dataset_name ?? "unknown"}`));
  const comparableDataset = selectedDatasets.size <= 1;
  const filteredRuns = useMemo(() => {
    const query = historySearch.trim().toLocaleLowerCase();
    if (!query) return experiments;
    return experiments.filter((run) => [run.id, run.model_name, run.dataset_name ?? "", ...Object.entries(run.hyperparameters ?? {}).flatMap(([key, value]) => [key, String(value)])]
      .some((value) => value.toLocaleLowerCase().includes(query)));
  }, [experiments, historySearch]);

  function toggle(id: string) {
    setSelected((current) => current.includes(id)
      ? current.filter((item) => item !== id)
      : current.length >= 3 ? current : [...current, id]);
  }

  return <>
    <PageHeader eyebrow="PERFORMANCE MONITORING" title="Model metrics" description="See how configurations perform over time, using saved evaluation results." action={<Button variant="outline" onClick={() => void refresh()}>↻ &nbsp; Refresh results</Button>} />
    {status === "error" && <InlineNotice tone="error">{error} The dashboard reads saved runs from Member 3’s model execution service.</InlineNotice>}
    {status === "loading" && !experiments.length && <LoadingState label="Loading model results…" />}
    <div className="section-heading"><div><h2>Latest holdout evaluation</h2><p>{latest ? `${latest.model_name} · ${latest.dataset_name ?? "Dataset not specified"}` : "No model run has a holdout test score yet"}</p></div>{latest?.created_at && <span className="timestamp-label">{new Date(latest.created_at).toLocaleString()}</span>}</div>
    <div className="metric-grid five-columns">
      {metricCards.map((metric) => <MetricCard key={metric.key} label={metric.title} value={formatMetric(latest?.metrics?.[metric.key])} helper={metric.note} icon={metric.icon} />)}
    </div>
    <Panel title="Performance trends" description="Explore how each holdout test metric changes across the latest saved runs">
      <MetricTrendChart experiments={experiments} />
    </Panel>
    <Panel title="Compare configurations" description="Select up to three runs to compare their parameters and holdout test scores." action={selected.length > 0 ? <Button size="sm" variant="ghost" onClick={() => setSelected([])}>Clear selection</Button> : undefined}>
      {selectedRuns.length > 1 && !comparableDataset && <InlineNotice tone="info">These runs use different datasets. Their scores are shown side by side, but direct ranking may not be meaningful.</InlineNotice>}
      {selectedRuns.length ? <div className="comparison-wrap"><table className="comparison-table"><thead><tr><th>Configuration / metric</th>{selectedRuns.map((run) => <th key={run.id}>{run.model_name}<small>{run.dataset_name}</small><small>{run.id.slice(0, 8)}</small></th>)}</tr></thead><tbody><tr><th>Hyperparameters</th>{selectedRuns.map((run) => <td key={run.id}>{Object.entries(run.hyperparameters ?? {}).map(([key, value]) => `${key}: ${typeof value === "object" && value !== null ? JSON.stringify(value) : String(value)}`).join(" · ") || "—"}</td>)}</tr>
        <tr className="comparison-section-row"><th colSpan={selectedRuns.length + 1}>Validation scores</th></tr>
        {metricCards.map((metric) => <tr key={`validation-${metric.key}`}><th>{metric.title}</th>{selectedRuns.map((run) => <td key={run.id}>{formatMetric(run.validation_metrics?.[metric.key])}</td>)}</tr>)}
        <tr className="comparison-section-row"><th colSpan={selectedRuns.length + 1}>Holdout test scores</th></tr>
        {metricCards.map((metric) => {
          const values = selectedRuns.map((run) => run.test_metrics?.[metric.key]).filter((value): value is number => Number.isFinite(value));
          const best = values.length ? Math.max(...values) : undefined;
          return <tr key={`test-${metric.key}`}><th>{metric.title}</th>{selectedRuns.map((run) => {
            const value = run.test_metrics?.[metric.key];
            const top = comparableDataset && value !== undefined && value === best;
            return <td key={run.id} data-best={top}>{formatMetric(value)}{top && <small className="comparison-best-label">Top selected score</small>}</td>;
          })}</tr>;
        })}
      </tbody></table></div> : <EmptyState icon="⇄" title="Choose runs to compare" description="Select up to three saved runs below. Their settings and holdout test metrics will appear side by side." />}
    </Panel>
    <Panel title="Experiment history" description={`${filteredRuns.length} of ${experiments.length} saved evaluations`} action={<span className="selection-count">{selected.length} / 3 selected</span>}>
      {experiments.length > 0 && <div className="metrics-history-tools"><label htmlFor="metrics-history-search">Search model, dataset, run ID, or parameter</label><Input id="metrics-history-search" type="search" value={historySearch} onChange={(event) => setHistorySearch(event.target.value)} placeholder="e.g. GradientBoosting or learning_rate" /></div>}
      {filteredRuns.length ? <ExperimentTable experiments={filteredRuns} selectable selectedIds={selected} onSelect={toggle} /> : experiments.length ? <EmptyState title="No matching runs" description="Clear or change the search to see saved experiment results." /> : <EmptyState title="Waiting for experiment results" description="When a model is run in Hyperparameter Tuning, its holdout scores and configuration will appear here." />}
    </Panel>
  </>;
}
