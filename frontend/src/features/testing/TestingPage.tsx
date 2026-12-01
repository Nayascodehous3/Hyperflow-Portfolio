import { Button } from "@chakra-ui/react";
import { PageHeader, Panel, EmptyState, InlineNotice, LoadingState } from "../../components/ui";
import { useExperiments } from "../../hooks";
import { formatMetric } from "../../components/ExperimentTable";

export default function TestingPage() {
  const { experiments, status, error, refresh } = useExperiments();
  return <>
    <PageHeader eyebrow="AUTOMATED TESTING" title="Model test results" description="Review measured holdout scores and optional pass/fail thresholds for the models you ran. Jest is configured for automated frontend contract checks." action={<Button variant="outline" onClick={() => void refresh()}>↻ Refresh results</Button>} />
    {status === "error" && <InlineNotice tone="error">{error}</InlineNotice>}
    {status === "loading" && !experiments.length && <LoadingState label="Loading model test results…" />}
    <Panel title="Evaluation runs" description="Model scores come from Member 3's execution service. A threshold is marked passed or failed only when you configured one for that run.">
      {experiments.length ? <div className="table-scroll"><table className="data-table"><thead><tr><th>Run</th><th>Model / dataset</th><th>Holdout accuracy</th><th>Holdout F1</th><th>Threshold checks</th><th>Status</th></tr></thead><tbody>
        {experiments.map(run => {
          const checks = Object.entries(run.benchmarks ?? {});
          const passed = checks.length > 0 && checks.every(([, check]) => check.passed);
          return <tr key={run.id}><td>{run.id.slice(0, 8)}</td><td>{run.model_name}<small className="muted-cell">{run.dataset_name}</small></td><td>{formatMetric(run.test_metrics?.accuracy)}</td><td>{formatMetric(run.test_metrics?.f1_score)}</td><td>{checks.length ? checks.map(([name, check]) => `${name}: ${formatMetric(check.actual)} / ${formatMetric(check.threshold)} ${check.passed ? "✓" : "✗"}`).join(" · ") : "No thresholds set"}</td><td>{checks.length ? passed ? "Passed" : "Failed" : "Measured"}</td></tr>;
        })}
      </tbody></table></div> : <EmptyState icon="✓" title="No model evaluations yet" description="Analyze and run a model from Hyperparameter Tuning. The measured test scores and any configured threshold checks will appear here." />}
    </Panel>
  </>;
}
