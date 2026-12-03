import {
  isAIExplanation,
  isApiErrorResponse,
  isCodeSnippet,
  isCodeSnippetListResponse,
  isCommentListResponse,
  isDebuggingIssue,
  isIssueListResponse,
  isIssueSummary,
  isRuntimeAnalysisResponse,
  isStaticAnalysisResponse,
  isTeamComment,
  type AIExplanation,
  type ApiErrorResponse,
  type CodeSnippet,
  type CodeSnippetCreateRequest,
  type CodeSnippetListResponse,
  type CommentCreateRequest,
  type CommentListResponse,
  type DebuggingIssue,
  type IssueCreateRequest,
  type IssueListParams,
  type IssueListResponse,
  type IssueSummary,
  type IssueStatusUpdateRequest,
  type RelatedListPagination,
  type RuntimeAnalysisRequest,
  type RuntimeAnalysisResponse,
  type StaticAnalysisRequest,
  type StaticAnalysisResponse,
  type TeamComment,
} from "./types";

export const DEFAULT_BACKEND_BASE_URL = "http://127.0.0.1:8000";
export const DEFAULT_REQUEST_TIMEOUT_MS = 15_000;
export const MAX_REQUEST_TIMEOUT_MS = 120_000;
export const DEFAULT_STATIC_ANALYSIS_TIMEOUT_MS = 45_000;
export const DEFAULT_RUNTIME_ANALYSIS_TIMEOUT_MS = 60_000;
const MAX_ISSUE_LIST_LIMIT = 100;
const MAX_RELATED_LIST_LIMIT = 100;
const MAX_RELATED_LIST_OFFSET = 1_000_000;

export interface DebuggingApiOptions {
  baseUrl?: string;
  port?: number;
  timeoutMs?: number;
  fetcher?: typeof fetch;
}

export interface RequestOptions {
  signal?: AbortSignal;
  timeoutMs?: number;
}

export interface DebuggingApi {
  listIssues(
    params?: IssueListParams,
    options?: RequestOptions,
  ): Promise<IssueListResponse>;
  getIssueSummary(options?: RequestOptions): Promise<IssueSummary>;
  analyzeStatic(
    request: StaticAnalysisRequest,
    options?: RequestOptions,
  ): Promise<StaticAnalysisResponse>;
  analyzeRuntime(
    request: RuntimeAnalysisRequest,
    options?: RequestOptions,
  ): Promise<RuntimeAnalysisResponse>;
  createIssue(
    request: IssueCreateRequest,
    options?: RequestOptions,
  ): Promise<DebuggingIssue>;
  getIssue(issueId: string, options?: RequestOptions): Promise<DebuggingIssue>;
  updateIssue(
    issueId: string,
    request: IssueStatusUpdateRequest,
    options?: RequestOptions,
  ): Promise<DebuggingIssue>;
  listSnippets(
    issueId: string,
    pagination?: RelatedListPagination,
    options?: RequestOptions,
  ): Promise<CodeSnippetListResponse>;
  createSnippet(
    issueId: string,
    request: CodeSnippetCreateRequest,
    options?: RequestOptions,
  ): Promise<CodeSnippet>;
  listComments(
    issueId: string,
    pagination?: RelatedListPagination,
    options?: RequestOptions,
  ): Promise<CommentListResponse>;
  createComment(
    issueId: string,
    request: CommentCreateRequest,
    options?: RequestOptions,
  ): Promise<TeamComment>;
  explainIssue(issueId: string, options?: RequestOptions): Promise<AIExplanation>;
}

export class DebuggingApiError extends Error {
  readonly status: number;
  readonly response: ApiErrorResponse | undefined;

  constructor(status: number, response?: ApiErrorResponse) {
    super(
      response
        ? errorMessage(response)
        : `The debugging request failed with HTTP ${status}.`,
    );
    this.name = "DebuggingApiError";
    this.status = status;
    this.response = response;
  }
}

export class DebuggingApiTimeoutError extends Error {
  constructor() {
    super("The debugging request timed out.");
    this.name = "DebuggingApiTimeoutError";
  }
}

export class DebuggingApiAbortedError extends Error {
  constructor() {
    super("The debugging request was cancelled.");
    this.name = "DebuggingApiAbortedError";
  }
}

export class DebuggingApiTransportError extends Error {
  constructor() {
    super("The debugging backend could not be reached.");
    this.name = "DebuggingApiTransportError";
  }
}

export class DebuggingApiProtocolError extends Error {
  constructor() {
    super("The debugging backend returned an unexpected response.");
    this.name = "DebuggingApiProtocolError";
  }
}

function errorMessage(response: ApiErrorResponse): string {
  if (typeof response.detail === "string") return response.detail;
  return response.detail[0]?.msg ?? "The debugging request was invalid.";
}

export function resolveBackendBaseUrl(
  baseUrl = DEFAULT_BACKEND_BASE_URL,
  port?: number,
): URL {
  let url: URL;
  try {
    url = new URL(baseUrl);
  } catch {
    throw new TypeError("The debugging backend URL is invalid.");
  }
  if (
    (url.protocol !== "http:" && url.protocol !== "https:") ||
    url.username ||
    url.password ||
    url.search ||
    url.hash
  ) {
    throw new TypeError("The debugging backend URL must be an HTTP(S) base URL.");
  }
  if (port !== undefined) {
    if (!Number.isInteger(port) || port < 1 || port > 65_535) {
      throw new RangeError("The debugging backend port is invalid.");
    }
    url.port = String(port);
  }
  url.pathname = url.pathname.replace(/\/+$/, "");
  return url;
}

export function encodePathParameter(value: string): string {
  if (
    !value ||
    value === "." ||
    value === ".." ||
    /[\\/\u0000-\u001f\u007f]/.test(value)
  ) {
    throw new TypeError("The debugging path parameter is invalid.");
  }
  return encodeURIComponent(value);
}

function buildEndpointUrl(baseUrl: URL, path: string): URL {
  const url = new URL(baseUrl.origin);
  const basePath = baseUrl.pathname.replace(/\/+$/, "");
  url.pathname = `${basePath}${path}`;
  return url;
}

function validateTimeout(timeoutMs: number): void {
  if (
    !Number.isInteger(timeoutMs) ||
    timeoutMs < 1 ||
    timeoutMs > MAX_REQUEST_TIMEOUT_MS
  ) {
    throw new RangeError(
      `Request timeout must be between 1 and ${MAX_REQUEST_TIMEOUT_MS} milliseconds.`,
    );
  }
}

function validateIssuePagination(params: IssueListParams): void {
  if (
    params.limit !== undefined &&
    (!Number.isInteger(params.limit) ||
      params.limit < 1 ||
      params.limit > MAX_ISSUE_LIST_LIMIT)
  ) {
    throw new RangeError("Issue list limit must be between 1 and 100.");
  }
  if (
    params.offset !== undefined &&
    (!Number.isSafeInteger(params.offset) || params.offset < 0)
  ) {
    throw new RangeError("Issue list offset must be a non-negative integer.");
  }
  if (
    params.diagnostic_type !== undefined &&
    (params.diagnostic_type.trim().length === 0 ||
      params.diagnostic_type.length > 100)
  ) {
    throw new RangeError("Diagnostic type must contain 1 to 100 characters.");
  }
}

function validateRelatedPagination(pagination: RelatedListPagination): void {
  if (
    pagination.limit !== undefined &&
    (!Number.isInteger(pagination.limit) ||
      pagination.limit < 1 ||
      pagination.limit > MAX_RELATED_LIST_LIMIT)
  ) {
    throw new RangeError("List limit must be between 1 and 100.");
  }
  if (
    pagination.offset !== undefined &&
    (!Number.isSafeInteger(pagination.offset) ||
      pagination.offset < 0 ||
      pagination.offset > MAX_RELATED_LIST_OFFSET)
  ) {
    throw new RangeError("List offset must be between 0 and 1000000.");
  }
}

function appendQuery(
  url: URL,
  values: Record<string, string | number | undefined>,
): URL {
  for (const [key, value] of Object.entries(values)) {
    if (value !== undefined) url.searchParams.set(key, String(value));
  }
  return url;
}

export function createDebuggingApi(
  options: DebuggingApiOptions = {},
): DebuggingApi {
  const baseUrl = resolveBackendBaseUrl(options.baseUrl, options.port);
  const timeoutMs = options.timeoutMs ?? DEFAULT_REQUEST_TIMEOUT_MS;
  validateTimeout(timeoutMs);
  const staticAnalysisTimeoutMs =
    options.timeoutMs ?? DEFAULT_STATIC_ANALYSIS_TIMEOUT_MS;
  const runtimeAnalysisTimeoutMs =
    options.timeoutMs ?? DEFAULT_RUNTIME_ANALYSIS_TIMEOUT_MS;
  const fetcher = options.fetcher ?? globalThis.fetch;
  if (typeof fetcher !== "function") {
    throw new Error("The browser Fetch API is not available.");
  }

  async function requestJson<T>(
    path: string | URL,
    method: "GET" | "POST" | "PATCH",
    body: unknown,
    isResponse: (value: unknown) => value is T,
    expectedStatus: number | readonly number[],
    requestOptions: RequestOptions = {},
  ): Promise<T> {
    const requestTimeout = requestOptions.timeoutMs ?? timeoutMs;
    validateTimeout(requestTimeout);

    const controller = new AbortController();
    let timedOut = false;
    const abortFromCaller = () => controller.abort();
    if (requestOptions.signal?.aborted) {
      controller.abort();
    } else {
      requestOptions.signal?.addEventListener("abort", abortFromCaller, {
        once: true,
      });
    }
    const timeoutHandle = globalThis.setTimeout(() => {
      timedOut = true;
      controller.abort();
    }, requestTimeout);

    try {
      const requestUrl =
        typeof path === "string" ? buildEndpointUrl(baseUrl, path) : path;
      const response = await fetcher(requestUrl, {
        method,
        credentials: "omit",
        headers: {
          Accept: "application/json",
          ...(body === undefined ? {} : { "Content-Type": "application/json" }),
        },
        ...(body === undefined ? {} : { body: JSON.stringify(body) }),
        signal: controller.signal,
      });

      const acceptedStatuses =
        typeof expectedStatus === "number" ? [expectedStatus] : expectedStatus;
      if (!acceptedStatuses.includes(response.status)) {
        let errorResponse: ApiErrorResponse | undefined;
        try {
          const errorBody: unknown = await response.json();
          if (isApiErrorResponse(errorBody)) errorResponse = errorBody;
        } catch {
          errorResponse = undefined;
        }
        throw new DebuggingApiError(response.status, errorResponse);
      }

      let payload: unknown;
      try {
        payload = await response.json();
      } catch {
        throw new DebuggingApiProtocolError();
      }
      if (!isResponse(payload)) throw new DebuggingApiProtocolError();
      return payload;
    } catch (error) {
      if (timedOut) throw new DebuggingApiTimeoutError();
      if (requestOptions.signal?.aborted) throw new DebuggingApiAbortedError();
      if (
        error instanceof DebuggingApiError ||
        error instanceof DebuggingApiProtocolError
      ) {
        throw error;
      }
      throw new DebuggingApiTransportError();
    } finally {
      globalThis.clearTimeout(timeoutHandle);
      requestOptions.signal?.removeEventListener("abort", abortFromCaller);
    }
  }

  function listIssues(
    params: IssueListParams = {},
    requestOptions?: RequestOptions,
  ): Promise<IssueListResponse> {
    validateIssuePagination(params);
    const url = appendQuery(buildEndpointUrl(baseUrl, "/api/issues"), {
      status: params.status,
      diagnostic_type: params.diagnostic_type,
      limit: params.limit,
      offset: params.offset,
    });
    return requestJson(
      url,
      "GET",
      undefined,
      isIssueListResponse,
      200,
      requestOptions,
    );
  }

  function listRelatedPath(
    issueId: string,
    resource: "snippets" | "comments",
    pagination: RelatedListPagination = {},
  ): URL {
    validateRelatedPagination(pagination);
    const url = appendQuery(
      buildEndpointUrl(
        baseUrl,
        `/api/issues/${encodePathParameter(issueId)}/${resource}`,
      ),
      {
        limit: pagination.limit,
        offset: pagination.offset,
      },
    );
    return url;
  }

  return {
    listIssues,
    getIssueSummary: (requestOptions) =>
      requestJson(
        "/api/issues/summary",
        "GET",
        undefined,
        isIssueSummary,
        200,
        requestOptions,
      ),
    analyzeStatic: (request, requestOptions) =>
      requestJson(
        "/api/debugging/analyze/static",
        "POST",
        request,
        isStaticAnalysisResponse,
        200,
        {
          ...requestOptions,
          timeoutMs: requestOptions?.timeoutMs ?? staticAnalysisTimeoutMs,
        },
      ),
    analyzeRuntime: (request, requestOptions) =>
      requestJson(
        "/api/debugging/analyze/runtime",
        "POST",
        request,
        isRuntimeAnalysisResponse,
        200,
        {
          ...requestOptions,
          timeoutMs: requestOptions?.timeoutMs ?? runtimeAnalysisTimeoutMs,
        },
      ),
    createIssue: (request, requestOptions) =>
      requestJson(
        "/api/issues",
        "POST",
        request,
        isDebuggingIssue,
        [200, 201],
        requestOptions,
      ),
    getIssue: (issueId, requestOptions) =>
      requestJson(
        `/api/issues/${encodePathParameter(issueId)}`,
        "GET",
        undefined,
        isDebuggingIssue,
        200,
        requestOptions,
      ),
    updateIssue: (issueId, request, requestOptions) =>
      requestJson(
        `/api/issues/${encodePathParameter(issueId)}`,
        "PATCH",
        request,
        isDebuggingIssue,
        200,
        requestOptions,
      ),
    listSnippets: (issueId, pagination, requestOptions) =>
      requestJson(
        listRelatedPath(issueId, "snippets", pagination),
        "GET",
        undefined,
        isCodeSnippetListResponse,
        200,
        requestOptions,
      ),
    createSnippet: (issueId, request, requestOptions) =>
      requestJson(
        `/api/issues/${encodePathParameter(issueId)}/snippets`,
        "POST",
        request,
        isCodeSnippet,
        201,
        requestOptions,
      ),
    listComments: (issueId, pagination, requestOptions) =>
      requestJson(
        listRelatedPath(issueId, "comments", pagination),
        "GET",
        undefined,
        isCommentListResponse,
        200,
        requestOptions,
      ),
    createComment: (issueId, request, requestOptions) =>
      requestJson(
        `/api/issues/${encodePathParameter(issueId)}/comments`,
        "POST",
        request,
        isTeamComment,
        201,
        requestOptions,
      ),
    explainIssue: (issueId, requestOptions) =>
      requestJson(
        `/api/issues/${encodePathParameter(issueId)}/explain`,
        "POST",
        undefined,
        isAIExplanation,
        200,
        requestOptions,
      ),
  };
}
