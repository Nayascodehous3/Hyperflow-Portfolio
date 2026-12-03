import type { BenchmarkStatus } from '../automated-testing/api'

export type Params = Record<string, unknown>
export type SplitPercentages = Record<'train' | 'validation' | 'test', number>
export interface DatasetSplit {
  source: 'script' | 'custom' | 'contract'
  percentages?: SplitPercentages
  counts?: SplitPercentages
  total?: number
}
export type Scores = Record<string, number>
export interface Model {
  id: string; label: string; line?: number; mode: 'automatic' | 'contract' | 'inspect'
  recipe?: {split?: {train_size?: number | null; test_size?: number | null}; pipeline?: boolean; steps?: {class: string; params: Params}[]; task?: string; dataset?: {csv?: string; loader?: string}}
  metrics?: Record<string, 'min' | 'max'>; params?: Params; reason?: string
}
export interface Analysis { models: Model[]; frameworks: string[]; source_digest: string; unresolved: string[]; contract_execution_enabled?: boolean }
export interface Proposal {
  parent_run_id: string; proposal_id: string; resolved_params: Params; reasoning: string; expected_impact: string
  demo_mode?: boolean; provider?: string | null
  policy_context?: {algorithm: string; epsilon: number; objective: string; direction: 'min'|'max'; strategy: 'cold_start'|'explore'|'exploit'; selected_action?: {mean_validation_reward: number; observations: number; latest_run_code: string} | null; actions?: {mean_validation_reward: number; observations: number; latest_run_code: string}[]}
}
export interface Changes { before: unknown; after: unknown }
export interface Difference {
  classification: string
  metrics: Record<string, { before: number; after: number; delta: number; outcome: string }>
}
export interface Comparison {
  parameter_changes?: Record<string, Changes> | null
  comparison_metric?: string
  lineage_scores?: Record<string, number | null>
  run_id: string; parent_run_id: string | null; baseline_run_id: string; previous_best_run_id: string | null
  best_run_id: string; comparison?: { validation_metrics: Difference; test_metrics: Difference }
  previous_best_validation?: Difference; primary_vs_previous_best?: string
}
export interface Row {
  benchmark?: BenchmarkStatus
  comparison_scope?: string; scope?: string; directions?: Record<string,string>
  dataset?: {name: string; source: string; id: string}; dataset_id?: string; best_metrics?: string[]
  run_id: string; run_code: string; timestamp: string; source: string; model_name: string
  primary_metric: string; validation_metrics: Scores; duration_seconds: number; is_best: boolean
}
export interface Run extends Omit<Row, 'is_best'> {
  source_digest: string; script_source?: string | null; validation_entry?: Model; hyperparameters: Params; test_metrics: Scores
  dataset_split?: DatasetSplit | null
  parent_run_id?: string | null
  model_overrides?: Params
  ai_response?: {resolved_params?: Params; applied_params?: Params; policy_context?: Proposal['policy_context']} | null
  benchmarks: Record<string, {threshold: number; actual: number; passed: boolean}>
  ai_validation_metrics: Scores | null
}
export interface Summary extends Comparison { benchmark?: BenchmarkStatus }
