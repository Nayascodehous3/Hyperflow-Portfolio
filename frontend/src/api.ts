import type { CodeSnippet, DebugIssue, ExperimentRequest, ExperimentRun, HyperparameterRecommendation, OptimizationResult, TrainingActivityRun } from "./types";
import { mapModelRun } from "./features/hyperparameter-tuning/experimentAdapter.mjs";
import { authorizedFetch, demoSocketProtocols } from "./demoAuth";

export interface RuffDiagnostic {
  type: "static_analysis";
  severity: "error" | "warning";
  code: string;
  message: string;
  file: string;
  line: number | null;
  column: number | null;
  end_line: number | null;
  end_column: number | null;
  documentation_url: string | null;
  fix_available: boolean;
  status: string;
}

export interface RuffAnalysisResult {
  success: boolean;
  category: string;
  total_issues: number;
  error_count: number;
  warning_count: number;
  issues: RuffDiagnostic[];
  has_errors: boolean;
}

export interface ModelEvaluationResult {
  run_id: string;
  model_name: string;
  primary_metric?: string;
  validation_metrics?: Record<string, number>;
  test_metrics?: Record<string, number>;
  hyperparameters?: Record<string, unknown>;
  benchmarks?: Record<string, { threshold: number; actual: number; passed: boolean }>;
  duration_seconds?: number;
  source?: string;
}

export interface ModelScriptCandidate {
  id: string;
  label: string;
  mode: "automatic" | "contract" | "inspect" | string;
  dataset_name?: string | null;
  dataset_source?: string | null;
  metrics?: Record<string, string>;
  params?: Record<string, unknown>;
  reason?: string;
}

export interface ModelScriptAnalysis {
  models: ModelScriptCandidate[];
  source_digest: string;
  contract_execution_enabled: boolean;
}

export interface MetricsInterpretation {
  explanation: string;
  limitations: string[];
  improvements: string[];
  provider: "openai" | "anthropic";
  mode: "live" | "mock" | "unavailable";
}

export type DebugEventType = "issue.created" | "issue.status_changed" | "issue.diagnostic_shared" | "snippet.created" | "comment.created";

export interface IssueComment {
  id: string;
  issue_id: string;
  author: string | null;
  body: string;
  created_at: string;
  updated_at: string;
}

export interface DebugSocketEvent {
  type: string;
  issue_id?: string;
  connected_count?: number;
  occurred_at?: string;
  message?: string;
}

const apiBase = (import.meta.env.VITE_API_BASE_URL ?? "").replace(/\/$/, "");

export class ApiError extends Error {
  constructor(message: string, readonly status?: number) {
    super(message);
    this.name = "ApiError";
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await authorizedFetch(`${apiBase}${path}`, {
      ...init,
      headers: {
        Accept: "application/json",
        ...(init?.body ? { "Content-Type": "application/json" } : {}),
        ...init?.headers,
      },
    });
  } catch {
    throw new ApiError("Could not reach the HyperFlow API. Check that the backend is running.");
  }

  const text = await response.text();
  let payload: unknown;
  try {
    payload = text ? JSON.parse(text) : null;
  } catch {
    payload = text;
  }
  if (!response.ok) {
    const message =
      payload && typeof payload === "object" && "detail" in payload
        ? String((payload as { detail: unknown }).detail)
        : `The API returned ${response.status}.`;
    throw new ApiError(message, response.status);
  }
  return payload as T;
}

function listFromPayload<T>(payload: unknown, key: string): T[] {
  if (Array.isArray(payload)) return payload as T[];
  if (payload && typeof payload === "object" && key in payload) {
    const items = (payload as Record<string, unknown>)[key];
    return Array.isArray(items) ? (items as T[]) : [];
  }
  return [];
}

export async function getExperiments(signal?: AbortSignal): Promise<ExperimentRun[]> {
  return listFromPayload<Parameters<typeof mapModelRun>[0]>(await request<unknown>("/model/runs", { signal }), "runs").map(mapModelRun);
}

export function getTrainingActivity(signal?: AbortSignal): Promise<{ runs: TrainingActivityRun[]; refresh_interval_ms: number }> {
  return request<{ runs: TrainingActivityRun[]; refresh_interval_ms: number }>("/model/activity", { signal });
}

export async function startExperiment(body: ExperimentRequest): Promise<ExperimentRun> {
  return request<ExperimentRun>("/api/experiments", {
    method: "POST",
    body: JSON.stringify(body),
  });
}

export async function recommendHyperparameters(body: {
  model_name: string;
  runs: { run_id: number; hyperparameters: Record<string, unknown>; accuracy: number; precision: number; recall: number; roc_auc: number }[];
}): Promise<HyperparameterRecommendation> {
  return request<HyperparameterRecommendation>("/ai/recommend-hyperparams", {
    method: "POST",
    body: JSON.stringify(body),
  });
}

export function interpretMetrics(body: {
  provider: "openai" | "claude";
  model_name: string;
  metrics: Record<string, number>;
  evaluation_context: string;
}): Promise<MetricsInterpretation> {
  return request<MetricsInterpretation>("/ai/interpret-metrics", {
    method: "POST",
    body: JSON.stringify(body),
  });
}

export function optimizeExperiments(body: {
  model_name: string;
  dataset_ref: string;
  trials: number;
  objective: "accuracy" | "f1_score";
  exploration_rate: number;
  suggested_params?: Record<string, unknown>;
}): Promise<OptimizationResult> {
  return request<OptimizationResult>("/api/experiments/optimize", {
    method: "POST",
    body: JSON.stringify(body),
  });
}

export function analyzePythonCode(code: string, signal?: AbortSignal): Promise<RuffAnalysisResult> {
  return request<RuffAnalysisResult>("/api/debug/analyze", {
    method: "POST",
    body: JSON.stringify({ code }),
    signal,
  });
}

export function analyzeModelScript(source: string): Promise<ModelScriptAnalysis> {
  return request<ModelScriptAnalysis>("/model/analyze", {
    method: "POST",
    body: JSON.stringify({ source }),
  });
}

export function runModelEvaluation(body: {
  source: string;
  model_id: string;
  source_digest: string;
  metric: string;
  trust_contract: boolean;
}): Promise<ModelEvaluationResult> {
  return request<ModelEvaluationResult>("/model/runs", {
    method: "POST",
    body: JSON.stringify({ ...body, approved: true }),
  });
}

export function getIssues(signal?: AbortSignal): Promise<DebugIssue[]> {
  return request<unknown>("/api/issues", { signal }).then((payload) =>
    listFromPayload<DebugIssue>(payload, "issues"),
  );
}

export async function createIssue(body: {
  title: string;
  description: string;
  diagnostic_type?: string;
  diagnostic_code?: string;
  file?: string;
  line?: number;
}): Promise<DebugIssue> {
  return request<DebugIssue>("/api/issues", { method: "POST", body: JSON.stringify(body) });
}

export async function addIssueSnippet(issueId: string, body: {
  author: string;
  language: string;
  filename: string;
  content: string;
}): Promise<CodeSnippet> {
  return request<CodeSnippet>(`/api/issues/${encodeURIComponent(issueId)}/snippets`, {
    method: "POST",
    body: JSON.stringify(body),
  });
}

export function getIssueSnippets(issueId: string, signal?: AbortSignal): Promise<CodeSnippet[]> {
  return request<unknown>(`/api/issues/${encodeURIComponent(issueId)}/snippets`, { signal }).then((payload) =>
    listFromPayload<CodeSnippet>(payload, "snippets"),
  );
}

export function getIssueComments(issueId: string, signal?: AbortSignal): Promise<IssueComment[]> {
  return request<IssueComment[]>(`/api/issues/${encodeURIComponent(issueId)}/comments`, { signal });
}

export function addIssueComment(issueId: string, body: { author: string; body: string }): Promise<IssueComment> {
  return request<IssueComment>(`/api/issues/${encodeURIComponent(issueId)}/comments`, {
    method: "POST",
    body: JSON.stringify(body),
  });
}

export async function setIssueStatus(id: string, status: "open" | "resolved"): Promise<DebugIssue> {
  return request<DebugIssue>(`/api/issues/${encodeURIComponent(id)}`, {
    method: "PATCH",
    body: JSON.stringify({ status }),
  });
}

export type AIProvider = "openai" | "claude";

export interface AssistantChatTurn { role: "user" | "assistant"; content: string }

export async function getCodeSuggestion(
  code: string,
  context: string,
  provider: AIProvider,
  userMessage = "Review this code and help me improve it.",
  conversation: AssistantChatTurn[] = [],
) {
  const controller = new AbortController();
  // Leave room for the backend's bounded 60-second provider request to finish.
  const timeout = window.setTimeout(() => controller.abort(), 75_000);
  try {
    return await request<unknown>("/ai/suggest-code", {
      method: "POST",
      body: JSON.stringify({ code_snippet: code, context, provider, user_message: userMessage, conversation }),
      signal: controller.signal,
    });
  } catch (cause) {
    if (controller.signal.aborted) {
      throw new ApiError("The AI suggestion took longer than 75 seconds. Check the backend terminal and provider connection, then try again.");
    }
    throw cause;
  } finally {
    window.clearTimeout(timeout);
  }
}

export interface CodeCompletionResult { completion: string; provider: AIProvider; available: boolean; message?: string | null }

export async function getCodeCompletion(input: {
  code: string; cursorOffset: number; modelFamily: string; framework: string; taskType: string; provider: AIProvider;
}, signal?: AbortSignal) {
  return request<CodeCompletionResult>("/ai/complete-code", {
    method: "POST", signal,
    body: JSON.stringify({ code_snippet: input.code, cursor_offset: input.cursorOffset, model_family: input.modelFamily, framework: input.framework, task_type: input.taskType, provider: input.provider }),
  });
}

export async function explainError(code: string, error: string, author = "Member 4") {
  return request<unknown>("/ai/explain-error", {
    method: "POST",
    body: JSON.stringify({ code_snippet: code, error_trace: error, author }),
  });
}

export function openDebugSocket(onMessage: (message: DebugSocketEvent) => void): WebSocket {
  const configuredUrl = import.meta.env.VITE_DEBUG_WEBSOCKET_URL;
  const base = apiBase || window.location.origin;
  const socketUrl = new URL(configuredUrl || base, window.location.href);
  if (socketUrl.protocol === "https:") socketUrl.protocol = "wss:";
  else if (socketUrl.protocol === "http:") socketUrl.protocol = "ws:";
  if (!configuredUrl) {
    socketUrl.pathname = "/ws/debug";
    socketUrl.search = "";
  }
  const socket = new WebSocket(socketUrl.toString(), demoSocketProtocols());
  socket.addEventListener("message", (event: MessageEvent<string>) => {
    try {
      const payload: unknown = JSON.parse(event.data);
      if (payload && typeof payload === "object" && "type" in payload) {
        onMessage(payload as DebugSocketEvent);
      }
    } catch {
      // Ignore malformed frames; the server only sends JSON event envelopes.
    }
  });
  return socket;
}

export function sendDebugEvent(socket: WebSocket | null, type: DebugEventType, issueId: string): boolean {
  if (!socket || socket.readyState !== WebSocket.OPEN) return false;
  socket.send(JSON.stringify({ type, issue_id: issueId }));
  return true;
}

export function responseText(payload: unknown): string {
  if (typeof payload === "string") return payload;
  if (payload && typeof payload === "object") {
    const result = payload as Record<string, unknown>;
    const parts = [
      ["Assistant", result.assistant_message],
      ["Suggested code", result.suggested_code],
      ["Explanation", result.explanation],
      ["Improvements", Array.isArray(result.improvements) ? result.improvements.join("\n• ") : undefined],
      ["Root cause", result.root_cause],
      ["In plain English", result.plain_english_explanation],
      ["Suggested fix", result.suggested_fix_code],
    ].filter((part): part is [string, string] => typeof part[1] === "string" && Boolean(part[1]));
    if (parts.length) return parts.map(([label, value]) => `${label}\n${value}`).join("\n\n");
    for (const key of ["suggestion", "content", "message", "result"]) {
      if (typeof result[key] === "string") return result[key] as string;
    }
  }
  return JSON.stringify(payload, null, 2) ?? String(payload);
}
