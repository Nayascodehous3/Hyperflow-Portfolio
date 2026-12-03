import type { DatasetSplit } from './features/hyperparameter-tuning/types';

export type MetricName = "accuracy" | "precision" | "recall" | "f1_score" | "roc_auc";

export interface ModelMetrics {
  [metric: string]: number | undefined;
  accuracy?: number;
  precision?: number;
  recall?: number;
  f1_score?: number;
  roc_auc?: number;
}

export interface ExperimentRun {
  id: string;
  created_at: string;
  model_name: string;
  dataset_name?: string;
  dataset_id?: string;
  dataset_source?: string;
  dataset_split?: DatasetSplit | null;
  status?: "queued" | "running" | "completed" | "failed" | string;
  hyperparameters: Record<string, unknown>;
  metrics?: ModelMetrics;
  validation_metrics?: ModelMetrics;
  test_metrics?: ModelMetrics;
  benchmarks?: Record<string, { threshold: number; actual: number; passed: boolean }>;
  reward?: number;
  optimizer_strategy?: string;
  objective?: string;
  comparison_scope?: string;
  directions?: Record<string, string>;
  source?: string;
}

export interface DebugIssue {
  id: string;
  fingerprint?: string;
  title: string;
  description: string;
  diagnostic_type?: string | null;
  diagnostic_code?: string | null;
  file?: string | null;
  line?: number | null;
  suggested_fix?: string | null;
  traceback?: string | null;
  status: "open" | "in_progress" | "resolved" | "closed" | string;
  created_at: string;
  updated_at?: string;
  resolved_at?: string | null;
}

export interface CodeSnippet {
  id: string;
  issue_id: string;
  author: string;
  language: string;
  filename: string;
  content: string;
  created_at: string;
}

export interface ExperimentRequest {
  model_name: string;
  dataset_ref: string;
  hyperparameters: Record<string, string | number | boolean>;
  evaluation: {
    test_size: number;
    stratify: boolean;
    random_state: number;
  };
  objective?: "accuracy" | "f1_score";
}

export interface HyperparameterRecommendation {
  recommended_params: Record<string, number | string | boolean>;
  reasoning: string;
  expected_impact: string;
}

export interface OptimizationResult {
  runs: ExperimentRun[];
  best_run: ExperimentRun;
  objective: "accuracy" | "f1_score";
  policy: string;
  exploration_rate: number;
  trials_completed: number;
}

export type ResourceStatus = "loading" | "ready" | "error";

export interface TrainingActivityRun {
  id: string;
  status: "running" | "completed" | "failed" | string;
  phase: string;
  model_name: string;
  dataset_name?: string | null;
  started_at: string;
  updated_at: string;
  run_id?: string | null;
  validation_metrics: ModelMetrics;
  test_metrics: ModelMetrics;
  duration_seconds?: number | null;
}
