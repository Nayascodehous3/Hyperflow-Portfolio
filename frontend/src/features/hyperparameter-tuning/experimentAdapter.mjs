/** Convert Member 3's saved-run response to the shared Member 4 dashboard shape. */
export function mapModelRun(run) {
  const validation = run.validation_metrics ?? {};
  const test = run.test_metrics ?? {};
  const metrics = test;
  return {
    id: run.run_id,
    created_at: run.timestamp,
    model_name: run.model_name,
    dataset_name: run.dataset?.name ?? "Dataset not identified",
    dataset_id: run.dataset_id ?? run.dataset?.id,
    dataset_source: run.dataset?.source,
    status: "completed",
    hyperparameters: run.hyperparameters ?? {},
    metrics,
    validation_metrics: validation,
    test_metrics: test,
    benchmarks: run.benchmarks ?? {},
    objective: run.primary_metric,
  };
}
