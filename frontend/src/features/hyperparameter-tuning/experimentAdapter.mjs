const aliases = {accuracy_score: 'accuracy', precision_score: 'precision', recall_score: 'recall', roc_auc_score: 'roc_auc'};
const normalize = (values = {}) => Object.fromEntries(Object.entries(values ?? {})
  .map(([key, value]) => [Object.hasOwn(aliases, key) ? aliases[key] : key, value]));

/** Convert Member 3's saved-run response to the shared Member 4 dashboard shape. */
export function mapModelRun(run) {
  const validation = normalize(run.validation_metrics);
  const test = normalize(run.test_metrics);
  const metrics = test;
  return {
    id: run.run_id,
    created_at: run.timestamp,
    model_name: run.model_name,
    dataset_name: run.dataset?.name ?? "Dataset not identified",
    dataset_id: run.dataset_id ?? run.dataset?.id,
    dataset_split: run.dataset_split,
    dataset_source: run.dataset?.source,
    status: "completed",
    hyperparameters: run.hyperparameters ?? {},
    metrics,
    validation_metrics: validation,
    test_metrics: test,
    benchmarks: run.benchmarks ?? {},
    source: run.source,
    directions: normalize(run.directions),
    comparison_scope: run.comparison_scope,
    objective: run.primary_metric,
  };
}
