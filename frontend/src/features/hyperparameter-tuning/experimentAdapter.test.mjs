import { describe, expect, test } from "@jest/globals";
import { mapModelRun } from "./experimentAdapter.mjs";

describe("mapModelRun", () => {
  test("passes Member 3's measured test scores and configuration into the shared dashboard", () => {
    const result = mapModelRun({
      run_id: "run-123",
      timestamp: "2026-12-01T12:00:00Z",
      model_name: "GradientBoostingClassifier",
      dataset: { name: "wine", source: "sklearn" },
      primary_metric: "f1_score",
      validation_metrics: { accuracy: 0.94, f1_score: 0.93 },
      test_metrics: { accuracy: 0.91, f1_score: 0.90 },
      hyperparameters: { learning_rate: 0.05, n_estimators: 120 },
      benchmarks: { accuracy: { threshold: 0.8, actual: 0.91, passed: true } },
    });

    expect(result.id).toBe("run-123");
    expect(result.metrics).toEqual({ accuracy: 0.91, f1_score: 0.90 });
    expect(result.validation_metrics).toEqual({ accuracy: 0.94, f1_score: 0.93 });
    expect(result.hyperparameters.learning_rate).toBe(0.05);
    expect(result.benchmarks.accuracy.passed).toBe(true);
  });

  test("maps classifier aliases and keeps regression holdout separate", () => {
    const result = mapModelRun({
      run_id: "mixed", model_name: "Model", source: "AI_RERUN",
      validation_metrics: { accuracy_score: .9, mean_absolute_error: .1 },
      test_metrics: { accuracy_score: .8, mean_absolute_error: .25, r2_score: -.5 },
      directions: { mean_absolute_error: "min" },
    });
    expect(result.test_metrics).toEqual({accuracy: .8, mean_absolute_error: .25, r2_score: -.5});
    expect(result.validation_metrics.mean_absolute_error).toBe(.1);
    expect(result.directions.mean_absolute_error).toBe("min");
    expect(result.source).toBe("AI_RERUN");
  });

  test("does not present validation scores as holdout test scores", () => {
    const result = mapModelRun({
      run_id: "legacy-1",
      timestamp: "2026-11-30T12:00:00Z",
      model_name: "Classifier",
      validation_metrics: { accuracy: 0.75 },
    });
    expect(result.metrics).toEqual({});
    expect(result.validation_metrics).toEqual({ accuracy: 0.75 });
    expect(result.benchmarks).toEqual({});
  });
});
