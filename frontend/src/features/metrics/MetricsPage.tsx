import { splitLabel } from "./trendGroups";
import { RefreshCw } from "lucide-react";
import { useMemo, useState } from "react";
import { Button, Input } from "@chakra-ui/react";
import { useExperiments } from "../../hooks";
import ExperimentTable, { availableMetrics, formatMetric, holdoutScores } from "../../components/ExperimentTable";
import MetricTrendChart from "../../components/MetricTrendChart";
import { EmptyState, InlineNotice, LoadingState, MetricCard, PageHeader, Panel } from "../../components/ui";

export default function MetricsPage() {
  const { experiments, status, error, refresh } = useExperiments();
  const [selected, setSelected] = useState<string[]>([]);
  const [historySearch, setHistorySearch] = useState("");
  const latest = experiments.find((run) => Object.values(holdoutScores(run)).some((value) => Number.isFinite(value)));
  const selectedRuns = experiments.filter((run) => selected.includes(run.id));
  const selectedDatasets = new Set(selectedRuns.map((run) => run.dataset_id ?? `${run.dataset_source ?? ""}:${run.dataset_name ?? "unknown"}`));
  const comparableDataset = selectedDatasets.size <= 1;
  const comparisonScope = selectedRuns[0]?.comparison_scope;
  const comparable = comparableDataset && comparisonScope && !comparisonScope.includes('"unverified"')
    && selectedRuns.every(run => run.comparison_scope === comparisonScope);
  const validationMetrics = availableMetrics(selectedRuns, run => run.validation_metrics ?? {});
  const testMetrics = availableMetrics(selectedRuns);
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
    <PageHeader eyebrow="PERFORMANCE MONITORING" title="Model metrics" description="See how configurations perform over time, using saved evaluation results." action={<Button className="page-refresh" variant="outline" onClick={() => void refresh()}><RefreshCw size={14} aria-hidden="true" /> Refresh results</Button>} />
    {status === "error" && <InlineNotice tone="error">{error} The dashboard reads saved runs from Member 3’s model execution service.</InlineNotice>}
    {status === "loading" && !experiments.length && <LoadingState label="Loading model results…" />}
    <div className="section-heading"><div><h2>Latest holdout evaluation</h2><p>{latest ? `${latest.model_name} · ${latest.dataset_name ?? "Dataset not specified"}` : "No model run has a holdout test score yet"}</p></div>{latest?.created_at && <span className="timestamp-label">{new Date(latest.created_at).toLocaleString()}</span>}</div>
    <div className="metric-grid five-columns">
      {latest && availableMetrics([latest]).map((metric) => <MetricCard key={metric.key} label={metric.label} value={formatMetric(holdoutScores(latest)[metric.key],metric.key)} helper="Holdout test" icon="-" />)}
    </div>
    <Panel title="Performance trends" description="Explore holdout scores by model and evaluation setup. Splits are shown as training / validation / holdout.">
      <MetricTrendChart experiments={experiments} />
    </Panel>
    <Panel title="Compare configurations" description="Select up to three runs to compare their validation and holdout test scores. Full configurations are available in Tuning." action={selected.length > 0 ? <Button size="sm" variant="ghost" onClick={() => setSelected([])}>Clear selection</Button> : undefined}>
      {selectedRuns.length > 1 && !comparable && <InlineNotice tone="info">These runs have different or unverified evaluation setups. Differences may reflect the data or split as well as hyperparameters.</InlineNotice>}
      {selectedRuns.length ? <div className="comparison-wrap"><table className="comparison-table insights-comparison"><thead><tr><th>Metric</th>{selectedRuns.map((run) => <th key={run.id}>{run.model_name}<small>{run.dataset_name}</small><small>{splitLabel(run.dataset_split)}</small><small title={run.id}>{run.id.slice(0, 8)}</small></th>)}</tr></thead><tbody>
        <tr className="comparison-section-row"><th colSpan={selectedRuns.length + 1}>Validation scores</th></tr>
        {validationMetrics.map((metric) => <tr key={`validation-${metric.key}`}><th>{metric.label}</th>{selectedRuns.map((run) => <td key={run.id}>{formatMetric(run.validation_metrics?.[metric.key],metric.key)}</td>)}</tr>)}
        <tr className="comparison-section-row"><th colSpan={selectedRuns.length + 1}>Holdout test scores</th></tr>
        {!testMetrics.length && <tr><td colSpan={selectedRuns.length + 1}>No holdout test scores for these runs.</td></tr>}
        {testMetrics.map((metric) => {
          const values = selectedRuns.map((run) => holdoutScores(run)[metric.key]).filter((value): value is number => Number.isFinite(value));
          const direction = selectedRuns[0]?.directions?.[metric.key];
          const ranked = comparable && values.length > 1 && selectedRuns.every(run => run.directions?.[metric.key] === direction);
          const best = ranked && direction === "min" ? Math.min(...values)
            : ranked && direction === "max" ? Math.max(...values) : undefined;
          return <tr key={`test-${metric.key}`}><th>{metric.label}</th>{selectedRuns.map((run) => {
            const value = holdoutScores(run)[metric.key];
            const top = value !== undefined && value === best;
            return <td key={run.id} data-best={top}>{formatMetric(value,metric.key)}{top && <small className="comparison-best-label">Top selected score</small>}</td>;
          })}</tr>;
        })}
      </tbody></table></div> : <EmptyState icon="⇄" title="Choose runs to compare" description="Select up to three saved runs below. Their validation and holdout test metrics will appear side by side." />}
    </Panel>
    <Panel title="Experiment history" description={`${filteredRuns.length} of ${experiments.length} saved evaluations`} action={<span className="selection-count">{selected.length} / 3 selected</span>}>
      {experiments.length > 0 && <div className="metrics-history-tools"><label htmlFor="metrics-history-search">Search model, dataset, run ID, or parameter</label><Input id="metrics-history-search" type="search" value={historySearch} onChange={(event) => setHistorySearch(event.target.value)} placeholder="e.g. GradientBoosting or learning_rate" /></div>}
      {filteredRuns.length ? <ExperimentTable experiments={filteredRuns} showConfiguration={false} selectable selectedIds={selected} onSelect={toggle} /> : experiments.length ? <EmptyState title="No matching runs" description="Clear or change the search to see saved experiment results." /> : <EmptyState title="Waiting for experiment results" description="When a model is run in Hyperparameter Tuning, its holdout scores and configuration will appear here." />}
    </Panel>
  </>;
}
