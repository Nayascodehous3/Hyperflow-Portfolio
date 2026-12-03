export type IssueStatus = "open" | "in_progress" | "resolved" | "closed";

// The backend accepts free-form diagnostic_type strings rather than an enum.
export type DiagnosticType = string;

export interface DebuggingIssue {
  id: string;
  fingerprint: string;
  title: string;
  description: string;
  diagnostic_type: DiagnosticType | null;
  diagnostic_code: string | null;
  file: string | null;
  line: number | null;
  column: number | null;
  end_line: number | null;
  end_column: number | null;
  status: IssueStatus;
  suggested_fix: string | null;
  documentation_url: string | null;
  traceback: string | null;
  created_at: string;
  updated_at: string;
  resolved_at: string | null;
}

export interface IssueListResponse {
  issues: DebuggingIssue[];
}

export interface IssueSummary {
  total_issues: number;
  open_issues: number;
  in_progress_issues: number;
  resolved_issues: number;
  closed_issues: number;
  resolution_rate: number;
}

export type ApprovedStaticAnalysisFile =
  | "demo_fixtures/sample_debug_clean.py"
  | "demo_fixtures/sample_debug_error.py";

export interface StaticAnalysisRequest {
  file: ApprovedStaticAnalysisFile;
}

export interface StaticAnalysisResponse {
  file: ApprovedStaticAnalysisFile;
  diagnostics_found: number;
  new_issue_count: number;
  existing_issue_count: number;
  issues: DebuggingIssue[];
}

export type ApprovedRuntimeAnalysisFile =
  | "demo_fixtures/sample_debug_clean.py"
  | "demo_fixtures/sample_debug_error.py"
  | "demo_fixtures/qda/01_perfect_qda.py"
  | "demo_fixtures/qda/02_almost_perfect_qda.py"
  | "demo_fixtures/qda/03_really_good_qda.py"
  | "demo_fixtures/qda/04_good_qda.py"
  | "demo_fixtures/qda/05_okay_qda.py"
  | "demo_fixtures/qda/06_bad_qda.py"
  | "demo_fixtures/qda/07_horrible_qda.py"
  | "demo_fixtures/sgd/01_good_sgd.py"
  | "demo_fixtures/sgd/02_perfect_sgd.py"
  | "demo_fixtures/sgd/03_bad_sgd.py"
  | "demo_fixtures/sgd/04_okay_sgd.py";

export interface RuntimeAnalysisRequest {
  file: ApprovedRuntimeAnalysisFile;
}

export type RuntimeAnalysisOutcome = "completed" | "runtime_error";

export interface RuntimeAnalysisResponse {
  file: ApprovedRuntimeAnalysisFile;
  outcome: RuntimeAnalysisOutcome;
  issue: DebuggingIssue | null;
  issue_created: boolean;
}

export interface IssueListParams {
  status?: IssueStatus;
  diagnostic_type?: DiagnosticType;
  limit?: number;
  offset?: number;
}

export interface RelatedListPagination {
  limit?: number;
  offset?: number;
}

export interface IssueCreateRequest {
  title: string;
  description: string;
  diagnostic_type?: DiagnosticType | null;
  diagnostic_code?: string | null;
  file?: string | null;
  line?: number | null;
  column?: number | null;
  end_line?: number | null;
  end_column?: number | null;
  status?: IssueStatus;
  suggested_fix?: string | null;
  documentation_url?: string | null;
  traceback?: string | null;
}

export interface IssueStatusUpdateRequest {
  status: IssueStatus;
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

export interface CodeSnippetListResponse {
  snippets: CodeSnippet[];
}

export interface CodeSnippetCreateRequest {
  author: string;
  language: string;
  filename: string;
  content: string;
}

export interface TeamComment {
  id: string;
  issue_id: string;
  author: string | null;
  body: string;
  created_at: string;
  updated_at: string;
}

export interface CommentListResponse {
  comments: TeamComment[];
}

export interface CommentCreateRequest {
  author: string;
  body: string;
}

export interface AIExplanation {
  issue_id: string;
  explanation: string;
  root_cause: string;
  suggested_fix: string;
  prevention_tips: string[];
  provider: "mock";
  generated_at: string;
}

export interface ApiValidationError {
  loc: Array<string | number>;
  msg: string;
  type: string;
}

export interface ApiErrorResponse {
  detail: string | ApiValidationError[];
}

export interface IssueListEventData {
  id: string;
  status: IssueStatus;
  created_at: string;
  updated_at: string;
}

export type WebSocketEvent<Type extends string, Data> = {
  type: Type;
  data: Data;
};

export type IssueListWebSocketEvent =
  | WebSocketEvent<"issue.created", IssueListEventData>
  | WebSocketEvent<"issue.updated", IssueListEventData>;

export type IssueWebSocketEvent =
  | WebSocketEvent<"issue.created", DebuggingIssue>
  | WebSocketEvent<"issue.updated", DebuggingIssue>
  | WebSocketEvent<"comment.created", TeamComment>
  | WebSocketEvent<"snippet.created", CodeSnippet>;

export type DebuggingWebSocketEvent =
  | IssueListWebSocketEvent
  | IssueWebSocketEvent;

export type WebSocketChannel =
  | { kind: "issues" }
  | { kind: "issue"; issueId: string };

export type ConnectionState =
  | "connecting"
  | "connected"
  | "reconnecting"
  | "disconnected"
  | "disposed";

export function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

export function isIssueStatus(value: unknown): value is IssueStatus {
  return (
    value === "open" ||
    value === "in_progress" ||
    value === "resolved" ||
    value === "closed"
  );
}

function isNullableString(value: unknown): value is string | null {
  return value === null || typeof value === "string";
}

function isNullableInteger(value: unknown): value is number | null {
  return value === null || (typeof value === "number" && Number.isInteger(value));
}

function isNonNegativeSafeInteger(value: unknown): value is number {
  return (
    typeof value === "number" &&
    Number.isSafeInteger(value) &&
    value >= 0
  );
}

export function isDebuggingIssue(value: unknown): value is DebuggingIssue {
  if (!isRecord(value)) return false;
  return (
    typeof value.id === "string" &&
    typeof value.fingerprint === "string" &&
    typeof value.title === "string" &&
    typeof value.description === "string" &&
    isNullableString(value.diagnostic_type) &&
    isNullableString(value.diagnostic_code) &&
    isNullableString(value.file) &&
    isNullableInteger(value.line) &&
    isNullableInteger(value.column) &&
    isNullableInteger(value.end_line) &&
    isNullableInteger(value.end_column) &&
    isIssueStatus(value.status) &&
    isNullableString(value.suggested_fix) &&
    isNullableString(value.documentation_url) &&
    isNullableString(value.traceback) &&
    typeof value.created_at === "string" &&
    typeof value.updated_at === "string" &&
    isNullableString(value.resolved_at)
  );
}

export function isIssueListResponse(value: unknown): value is IssueListResponse {
  return (
    isRecord(value) &&
    Array.isArray(value.issues) &&
    value.issues.every(isDebuggingIssue)
  );
}

export function isIssueSummary(value: unknown): value is IssueSummary {
  if (!isRecord(value) || Object.keys(value).length !== 6) return false;
  if (
    !isNonNegativeSafeInteger(value.total_issues) ||
    !isNonNegativeSafeInteger(value.open_issues) ||
    !isNonNegativeSafeInteger(value.in_progress_issues) ||
    !isNonNegativeSafeInteger(value.resolved_issues) ||
    !isNonNegativeSafeInteger(value.closed_issues)
  ) {
    return false;
  }

  const statusTotal =
    value.open_issues +
    value.in_progress_issues +
    value.resolved_issues +
    value.closed_issues;
  const expectedRate =
    value.total_issues === 0
      ? 0
      : (value.resolved_issues + value.closed_issues) / value.total_issues;
  return (
    Number.isSafeInteger(statusTotal) &&
    value.total_issues === statusTotal &&
    typeof value.resolution_rate === "number" &&
    Number.isFinite(value.resolution_rate) &&
    value.resolution_rate >= 0 &&
    value.resolution_rate <= 1 &&
    value.resolution_rate === expectedRate
  );
}

export function isStaticAnalysisResponse(
  value: unknown,
): value is StaticAnalysisResponse {
  if (
    !isRecord(value) ||
    Object.keys(value).length !== 5 ||
    (value.file !== "demo_fixtures/sample_debug_clean.py" &&
      value.file !== "demo_fixtures/sample_debug_error.py") ||
    !isNonNegativeSafeInteger(value.diagnostics_found) ||
    !isNonNegativeSafeInteger(value.new_issue_count) ||
    !isNonNegativeSafeInteger(value.existing_issue_count) ||
    !Array.isArray(value.issues) ||
    !value.issues.every(isDebuggingIssue)
  ) {
    return false;
  }

  return (
    Number.isSafeInteger(value.new_issue_count + value.existing_issue_count) &&
    value.diagnostics_found ===
      value.new_issue_count + value.existing_issue_count &&
    value.diagnostics_found === value.issues.length
  );
}

const APPROVED_RUNTIME_ANALYSIS_FILES: ReadonlySet<string> = new Set([
  "demo_fixtures/sample_debug_clean.py",
  "demo_fixtures/sample_debug_error.py",
  "demo_fixtures/qda/01_perfect_qda.py",
  "demo_fixtures/qda/02_almost_perfect_qda.py",
  "demo_fixtures/qda/03_really_good_qda.py",
  "demo_fixtures/qda/04_good_qda.py",
  "demo_fixtures/qda/05_okay_qda.py",
  "demo_fixtures/qda/06_bad_qda.py",
  "demo_fixtures/qda/07_horrible_qda.py",
  "demo_fixtures/sgd/01_good_sgd.py",
  "demo_fixtures/sgd/02_perfect_sgd.py",
  "demo_fixtures/sgd/03_bad_sgd.py",
  "demo_fixtures/sgd/04_okay_sgd.py",
]);

export function isRuntimeAnalysisResponse(
  value: unknown,
): value is RuntimeAnalysisResponse {
  if (
    !isRecord(value) ||
    Object.keys(value).length !== 4 ||
    typeof value.file !== "string" ||
    !APPROVED_RUNTIME_ANALYSIS_FILES.has(value.file) ||
    (value.outcome !== "completed" && value.outcome !== "runtime_error") ||
    typeof value.issue_created !== "boolean"
  ) {
    return false;
  }

  if (value.outcome === "completed") {
    return value.issue === null && !value.issue_created;
  }

  return (
    isRecord(value.issue) &&
    Object.keys(value.issue).length === 18 &&
    isDebuggingIssue(value.issue) &&
    value.issue.diagnostic_type === "runtime_error" &&
    value.issue.file === value.file &&
    typeof value.issue.diagnostic_code === "string" &&
    value.issue.diagnostic_code.length > 0 &&
    (value.issue.line === null ||
      (Number.isSafeInteger(value.issue.line) && value.issue.line >= 1)) &&
    typeof value.issue.traceback === "string" &&
    value.issue.traceback.length > 0
  );
}

export function isCodeSnippet(value: unknown): value is CodeSnippet {
  return (
    isRecord(value) &&
    typeof value.id === "string" &&
    typeof value.issue_id === "string" &&
    typeof value.author === "string" &&
    typeof value.language === "string" &&
    typeof value.filename === "string" &&
    typeof value.content === "string" &&
    typeof value.created_at === "string"
  );
}

export function isCodeSnippetListResponse(
  value: unknown,
): value is CodeSnippetListResponse {
  return (
    isRecord(value) &&
    Array.isArray(value.snippets) &&
    value.snippets.every(isCodeSnippet)
  );
}

export function isTeamComment(value: unknown): value is TeamComment {
  return (
    isRecord(value) &&
    typeof value.id === "string" &&
    typeof value.issue_id === "string" &&
    isNullableString(value.author) &&
    typeof value.body === "string" &&
    typeof value.created_at === "string" &&
    typeof value.updated_at === "string"
  );
}

export function isCommentListResponse(
  value: unknown,
): value is CommentListResponse {
  return (
    isRecord(value) &&
    Array.isArray(value.comments) &&
    value.comments.every(isTeamComment)
  );
}

export function isAIExplanation(value: unknown): value is AIExplanation {
  return (
    isRecord(value) &&
    typeof value.issue_id === "string" &&
    typeof value.explanation === "string" &&
    typeof value.root_cause === "string" &&
    typeof value.suggested_fix === "string" &&
    Array.isArray(value.prevention_tips) &&
    value.prevention_tips.every((tip) => typeof tip === "string") &&
    value.provider === "mock" &&
    typeof value.generated_at === "string"
  );
}

export function isApiErrorResponse(value: unknown): value is ApiErrorResponse {
  if (!isRecord(value)) return false;
  if (typeof value.detail === "string") return true;
  return (
    Array.isArray(value.detail) &&
    value.detail.every(
      (item) =>
        isRecord(item) &&
        Array.isArray(item.loc) &&
        item.loc.every(
          (part) => typeof part === "string" || typeof part === "number",
        ) &&
        typeof item.msg === "string" &&
        typeof item.type === "string",
    )
  );
}

function isIssueListEventData(value: unknown): value is IssueListEventData {
  return (
    isRecord(value) &&
    Object.keys(value).length === 4 &&
    typeof value.id === "string" &&
    isIssueStatus(value.status) &&
    typeof value.created_at === "string" &&
    typeof value.updated_at === "string"
  );
}

export function isIssueListWebSocketEvent(
  value: unknown,
): value is IssueListWebSocketEvent {
  return (
    isRecord(value) &&
    Object.keys(value).length === 2 &&
    (value.type === "issue.created" || value.type === "issue.updated") &&
    isIssueListEventData(value.data)
  );
}

export function isIssueWebSocketEvent(
  value: unknown,
): value is IssueWebSocketEvent {
  if (!isRecord(value)) return false;
  if (value.type === "issue.created" || value.type === "issue.updated") {
    return isDebuggingIssue(value.data);
  }
  if (value.type === "comment.created") return isTeamComment(value.data);
  if (value.type === "snippet.created") return isCodeSnippet(value.data);
  return false;
}
