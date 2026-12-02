import type { DatasetSplit } from './types';
import type { ExperimentRun, ModelMetrics } from "../../types";

export interface ModelRunHistoryRecord {
  run_id: string;
  timestamp: string;
  model_name: string;
  dataset_id?: string;
  dataset_split?: DatasetSplit | null;
  dataset?: { name?: string; source?: string; id?: string } | null;
  primary_metric?: string;
  source?: string;
  comparison_scope?: string;
  directions?: Record<string, string>;
  validation_metrics?: ModelMetrics;
  test_metrics?: ModelMetrics;
  hyperparameters?: Record<string, unknown>;
  benchmarks?: Record<string, { threshold: number; actual: number; passed: boolean }>;
}

export function mapModelRun(run: ModelRunHistoryRecord): ExperimentRun;
