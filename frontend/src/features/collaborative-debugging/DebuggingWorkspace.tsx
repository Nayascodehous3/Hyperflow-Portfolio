import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import type { FormEvent } from "react";
import {
  Box,
  Button,
  Heading,
  Input,
  Stack,
  Text,
  Textarea,
} from "@chakra-ui/react";
import {
  createDebuggingApi,
  DebuggingApiAbortedError,
  type DebuggingApi,
} from "@/features/debugging/api";
import {
  createIssueListWebSocket,
  createIssueWebSocket,
} from "@/features/debugging/websocket";
import {
  isDebuggingIssue,
  isIssueStatus,
} from "@/features/debugging/types";
import type {
  AIExplanation,
  ApprovedRuntimeAnalysisFile,
  ApprovedStaticAnalysisFile,
  CodeSnippet,
  ConnectionState,
  DebuggingIssue,
  IssueStatus,
  IssueSummary,
  TeamComment,
} from "@/features/debugging/types";
import "./debugging-workspace.css";

const PAGE_SIZE = 50;
const ISSUE_STATUSES: readonly IssueStatus[] = [
  "open",
  "in_progress",
  "resolved",
  "closed",
];
const STATIC_FILES: readonly ApprovedStaticAnalysisFile[] = [
  "demo_fixtures/sample_debug_clean.py",
  "demo_fixtures/sample_debug_error.py",
];
const RUNTIME_FILES: readonly ApprovedRuntimeAnalysisFile[] = [
  ...STATIC_FILES,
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
];
const CODE_LANGUAGES = ["python", "javascript", "typescript", "json", "text"];

const defaultApi = createDebuggingApi({
  baseUrl:
    import.meta.env.VITE_DEBUGGING_API_BASE_URL ??
    import.meta.env.VITE_API_BASE_URL ??
    window.location.origin,
});

interface DebuggingWorkspaceProps {
  api?: DebuggingApi;
  createSocket?: (url: string) => WebSocket;
}

function isStaticFile(value: string): value is ApprovedStaticAnalysisFile {
  return STATIC_FILES.some((file) => file === value);
}

function errorText(error: unknown, fallback: string): string {
  if (error instanceof DebuggingApiAbortedError) return "";
  return error instanceof Error && error.message ? error.message : fallback;
}

function upsertById<T extends { id: string }>(items: T[], item: T): T[] {
  const index = items.findIndex((current) => current.id === item.id);
  if (index < 0) return [...items, item];
  return items.map((current, currentIndex) =>
    currentIndex === index ? item : current,
  );
}

function formatTimestamp(value: string): string {
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? value : date.toLocaleString();
}

function SummaryCards({ summary }: { summary: IssueSummary | null }) {
  const values = [
    ["Total issues", summary?.total_issues],
    ["Open", summary?.open_issues],
    ["In progress", summary?.in_progress_issues],
    ["Resolved", summary?.resolved_issues],
    ["Closed", summary?.closed_issues],
    [
      "Resolution rate",
      summary ? `${(summary.resolution_rate * 100).toFixed(0)}%` : undefined,
    ],
  ] as const;

  return (
    <section className="debugging-summary" aria-label="Issue dashboard summary">
      {values.map(([label, value]) => (
        <Box className="debugging-stat" key={label}>
          <Text className="debugging-stat-label">{label}</Text>
          <Text className="debugging-stat-value" aria-live="polite">
            {value ?? "—"}
          </Text>
        </Box>
      ))}
    </section>
  );
}

function ConnectionIndicator({
  state,
  label,
}: {
  state: ConnectionState;
  label: string;
}) {
  return (
    <span
      className={`debugging-connection debugging-connection-${state}`}
      role="status"
      aria-live="polite"
    >
      <span className="debugging-connection-dot" aria-hidden="true" />
      <span>
        {label}: {state}
      </span>
    </span>
  );
}

export function DebuggingWorkspace({
  api = defaultApi,
  createSocket,
}: DebuggingWorkspaceProps) {
  const [summary, setSummary] = useState<IssueSummary | null>(null);
  const [issues, setIssues] = useState<DebuggingIssue[]>([]);
  const [selectedIssueId, setSelectedIssueId] = useState<string | null>(null);
  const [selectedIssue, setSelectedIssue] = useState<DebuggingIssue | null>(
    null,
  );
  const [snippets, setSnippets] = useState<CodeSnippet[]>([]);
  const [comments, setComments] = useState<TeamComment[]>([]);
  const [pageOffset, setPageOffset] = useState(0);
  const [hasNextPage, setHasNextPage] = useState(false);
  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState<IssueStatus | "all">("all");
  const [typeFilter, setTypeFilter] = useState("all");
  const [selectedFile, setSelectedFile] = useState("");
  const [summaryLoading, setSummaryLoading] = useState(true);
  const [issueListLoading, setIssueListLoading] = useState(true);
  const [detailLoading, setDetailLoading] = useState(false);
  const [analysisPending, setAnalysisPending] = useState<
    "static" | "runtime" | null
  >(null);
  const [analysisMessage, setAnalysisMessage] = useState("");
  const [analysisError, setAnalysisError] = useState("");
  const [dashboardError, setDashboardError] = useState("");
  const [detailError, setDetailError] = useState("");
  const [liveError, setLiveError] = useState("");
  const [listConnection, setListConnection] =
    useState<ConnectionState>("disconnected");
  const [issueConnection, setIssueConnection] =
    useState<ConnectionState>("disconnected");
  const [statusDraft, setStatusDraft] = useState<IssueStatus>("open");
  const [statusPending, setStatusPending] = useState(false);
  const [explanation, setExplanation] = useState<AIExplanation | null>(null);
  const [explanationPending, setExplanationPending] = useState(false);
  const [explanationError, setExplanationError] = useState("");
  const [snippetAuthor, setSnippetAuthor] = useState("");
  const [snippetLanguage, setSnippetLanguage] = useState("python");
  const [snippetFilename, setSnippetFilename] = useState("");
  const [snippetContent, setSnippetContent] = useState("");
  const [snippetPending, setSnippetPending] = useState(false);
  const [snippetError, setSnippetError] = useState("");
  const [commentAuthor, setCommentAuthor] = useState("");
  const [commentBody, setCommentBody] = useState("");
  const [commentPending, setCommentPending] = useState(false);
  const [commentError, setCommentError] = useState("");

  const selectedIssueIdRef = useRef(selectedIssueId);
  const dashboardController = useRef<AbortController | null>(null);
  const detailController = useRef<AbortController | null>(null);
  const explanationController = useRef<AbortController | null>(null);
  const explanationRequestId = useRef(0);
  const loadDashboardRef = useRef<(offset?: number) => Promise<void>>(
    async () => {},
  );
  const loadIssueDataRef = useRef<(issueId: string) => Promise<void>>(
    async () => {},
  );

  useEffect(() => {
    selectedIssueIdRef.current = selectedIssueId;
  }, [selectedIssueId]);

  function selectIssue(issue: DebuggingIssue) {
    selectedIssueIdRef.current = issue.id;
    explanationRequestId.current += 1;
    explanationController.current?.abort();
    explanationController.current = null;
    setExplanation(null);
    setExplanationError("");
    setExplanationPending(false);
    setSelectedIssueId(issue.id);
    setSelectedIssue(issue);
  }

  useEffect(() => {
    setStatusDraft(selectedIssue?.status ?? "open");
  }, [selectedIssue?.id, selectedIssue?.status]);

  useEffect(
    () => () => {
      explanationRequestId.current += 1;
      explanationController.current?.abort();
    },
    [],
  );

  const loadDashboard = useCallback(async (requestedOffset = pageOffset) => {
    dashboardController.current?.abort();
    const controller = new AbortController();
    dashboardController.current = controller;
    setSummaryLoading(true);
    setIssueListLoading(true);
    setDashboardError("");

    try {
      const [nextSummary, response] = await Promise.all([
        api.getIssueSummary({ signal: controller.signal }),
        api.listIssues(
          { limit: PAGE_SIZE + 1, offset: requestedOffset },
          { signal: controller.signal },
        ),
      ]);
      if (controller.signal.aborted) return;
      setSummary(nextSummary);
      setIssues(response.issues.slice(0, PAGE_SIZE));
      setHasNextPage(response.issues.length > PAGE_SIZE);
      if (!selectedIssueIdRef.current && response.issues[0]) {
        selectIssue(response.issues[0]);
      }
    } catch (error) {
      if (!controller.signal.aborted) {
        setDashboardError(
          errorText(error, "Could not load debugging issues."),
        );
      }
    } finally {
      if (!controller.signal.aborted) {
        setSummaryLoading(false);
        setIssueListLoading(false);
      }
    }
  }, [api, pageOffset]);

  const loadIssueData = useCallback(
    async (issueId: string) => {
      detailController.current?.abort();
      const controller = new AbortController();
      detailController.current = controller;
      setDetailLoading(true);
      setDetailError("");

      try {
        const [issue, commentResponse, snippetResponse] = await Promise.all([
          api.getIssue(issueId, { signal: controller.signal }),
          api.listComments(issueId, {}, { signal: controller.signal }),
          api.listSnippets(issueId, {}, { signal: controller.signal }),
        ]);
        if (
          controller.signal.aborted ||
          selectedIssueIdRef.current !== issueId
        ) {
          return;
        }
        setSelectedIssue(issue);
        setComments(commentResponse.comments);
        setSnippets(snippetResponse.snippets);
      } catch (error) {
        if (
          !controller.signal.aborted &&
          selectedIssueIdRef.current === issueId
        ) {
          setDetailError(
            errorText(error, "Could not load the selected issue."),
          );
        }
      } finally {
        if (!controller.signal.aborted) setDetailLoading(false);
      }
    },
    [api],
  );

  useEffect(() => {
    loadDashboardRef.current = loadDashboard;
  }, [loadDashboard]);

  useEffect(() => {
    loadIssueDataRef.current = loadIssueData;
  }, [loadIssueData]);

  useEffect(() => {
    void loadDashboard();
    return () => dashboardController.current?.abort();
  }, [loadDashboard]);

  useEffect(() => {
    if (!selectedIssueId) {
      setSelectedIssue(null);
      setComments([]);
      setSnippets([]);
      setIssueConnection("disconnected");
      return;
    }
    void loadIssueData(selectedIssueId);
    return () => detailController.current?.abort();
  }, [loadIssueData, selectedIssueId]);

  useEffect(() => {
    const socket = createIssueListWebSocket({
      createSocket,
      onStateChange: (state) => {
        setListConnection(state);
        if (state === "connected") setLiveError("");
      },
      onError: (error) => setLiveError(error.message),
      onEvent: (event) => {
        if (event.type === "issue.created") {
          setPageOffset(0);
          void loadDashboardRef.current(0);
        } else {
          void loadDashboardRef.current();
        }
      },
      onReconnected: () => loadDashboardRef.current(),
    });
    socket.connect();
    return () => socket.dispose();
  }, [createSocket]);

  useEffect(() => {
    if (!selectedIssueId) return;

    const socket = createIssueWebSocket(selectedIssueId, {
      createSocket,
      onStateChange: (state) => {
        setIssueConnection(state);
        if (state === "connected") setLiveError("");
      },
      onError: (error) => setLiveError(error.message),
      onEvent: (event) => {
        if (event.type === "issue.created" || event.type === "issue.updated") {
          if (isDebuggingIssue(event.data)) {
            setSelectedIssue(event.data);
          }
          void loadDashboardRef.current();
          return;
        }
        if (event.type === "comment.created") {
          setComments((current) => upsertById(current, event.data));
          return;
        }
        setSnippets((current) => upsertById(current, event.data));
      },
      onReconnected: async () => {
        await Promise.all([
          loadDashboardRef.current(),
          loadIssueDataRef.current(selectedIssueId),
        ]);
      },
    });
    socket.connect();
    return () => socket.dispose();
  }, [createSocket, selectedIssueId]);

  const diagnosticTypes = useMemo(
    () =>
      [...new Set(issues.map((issue) => issue.diagnostic_type ?? "unknown"))]
        .sort((left, right) => left.localeCompare(right)),
    [issues],
  );

  const visibleIssues = useMemo(() => {
    const normalizedSearch = search.trim().toLowerCase();
    return issues.filter((issue) => {
      const matchesStatus =
        statusFilter === "all" || issue.status === statusFilter;
      const matchesType =
        typeFilter === "all" ||
        (issue.diagnostic_type ?? "unknown") === typeFilter;
      const searchable = [
        issue.title,
        issue.description,
        issue.file ?? "",
        issue.diagnostic_code ?? "",
      ]
        .join(" ")
        .toLowerCase();
      return (
        matchesStatus &&
        matchesType &&
        (!normalizedSearch || searchable.includes(normalizedSearch))
      );
    });
  }, [issues, search, statusFilter, typeFilter]);

  async function runStaticAnalysis() {
    if (!isStaticFile(selectedFile)) return;
    setAnalysisPending("static");
    setAnalysisMessage("");
    setAnalysisError("");
    try {
      const result = await api.analyzeStatic({ file: selectedFile });
      setAnalysisMessage(
        result.diagnostics_found === 0
          ? "Static analysis completed with no diagnostics."
          : `Static analysis found ${result.diagnostics_found}: ${result.new_issue_count} new, ${result.existing_issue_count} already recorded.`,
      );
      if (result.issues[0]) {
        selectIssue(result.issues[0]);
      }
      await loadDashboardRef.current();
    } catch (error) {
      setAnalysisError(
        errorText(error, "Static analysis could not be completed."),
      );
    } finally {
      setAnalysisPending(null);
    }
  }

  async function runRuntimeAnalysis() {
    const approvedFile = RUNTIME_FILES.find((file) => file === selectedFile);
    if (!approvedFile) return;
    setAnalysisPending("runtime");
    setAnalysisMessage("");
    setAnalysisError("");
    try {
      const result = await api.analyzeRuntime({ file: approvedFile });
      if (result.outcome === "completed") {
        setAnalysisMessage("Runtime analysis completed with no runtime error.");
      } else {
        if (!result.issue) {
          throw new Error(
            "Runtime analysis returned an error without its persisted issue.",
          );
        }
        setAnalysisMessage(
          result.issue_created
            ? "Runtime error recorded as a new issue."
            : "Runtime error matched an existing issue.",
        );
        selectIssue(result.issue);
      }
      await loadDashboardRef.current();
    } catch (error) {
      setAnalysisError(
        errorText(error, "Runtime analysis could not be completed."),
      );
    } finally {
      setAnalysisPending(null);
    }
  }

  async function updateIssueStatus() {
    if (!selectedIssue || statusDraft === selectedIssue.status) return;
    setStatusPending(true);
    setDetailError("");
    try {
      const updated = await api.updateIssue(selectedIssue.id, {
        status: statusDraft,
      });
      setSelectedIssue(updated);
      setIssues((current) =>
        current.map((issue) => (issue.id === updated.id ? updated : issue)),
      );
      await loadDashboardRef.current();
    } catch (error) {
      setDetailError(errorText(error, "Could not update issue status."));
    } finally {
      setStatusPending(false);
    }
  }

  async function requestExplanation() {
    if (!selectedIssue) return;
    const issueId = selectedIssue.id;
    const requestId = ++explanationRequestId.current;
    explanationController.current?.abort();
    const controller = new AbortController();
    explanationController.current = controller;
    setExplanation(null);
    setExplanationError("");
    setExplanationPending(true);
    try {
      const result = await api.explainIssue(issueId, {
        signal: controller.signal,
      });
      if (
        requestId === explanationRequestId.current &&
        selectedIssueIdRef.current === issueId
      ) {
        setExplanation(result);
      }
    } catch (error) {
      if (
        !controller.signal.aborted &&
        requestId === explanationRequestId.current
      ) {
        setExplanationError(
          errorText(error, "Could not request an issue explanation."),
        );
      }
    } finally {
      if (requestId === explanationRequestId.current) {
        explanationController.current = null;
        setExplanationPending(false);
      }
    }
  }

  async function submitSnippet(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!selectedIssue) return;
    setSnippetError("");
    if (
      !snippetAuthor.trim() ||
      !snippetFilename.trim() ||
      !snippetContent.trim()
    ) {
      setSnippetError("Author, filename, and code are required.");
      return;
    }
    setSnippetPending(true);
    try {
      const created = await api.createSnippet(selectedIssue.id, {
        author: snippetAuthor.trim(),
        language: snippetLanguage,
        filename: snippetFilename.trim(),
        content: snippetContent,
      });
      setSnippets((current) => upsertById(current, created));
      setSnippetAuthor("");
      setSnippetFilename("");
      setSnippetContent("");
    } catch (error) {
      setSnippetError(errorText(error, "Could not share this code snippet."));
    } finally {
      setSnippetPending(false);
    }
  }

  async function submitComment(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!selectedIssue) return;
    setCommentError("");
    if (!commentAuthor.trim() || !commentBody.trim()) {
      setCommentError("Author and comment are required.");
      return;
    }
    setCommentPending(true);
    try {
      const created = await api.createComment(selectedIssue.id, {
        author: commentAuthor.trim(),
        body: commentBody.trim(),
      });
      setComments((current) => upsertById(current, created));
      setCommentAuthor("");
      setCommentBody("");
    } catch (error) {
      setCommentError(errorText(error, "Could not post this comment."));
    } finally {
      setCommentPending(false);
    }
  }

  const canRunStatic = isStaticFile(selectedFile);
  const analysisBusy = analysisPending !== null;

  return (
    <div className="debugging-workspace">
      <Box as="header" className="debugging-heading">
        <div>
          <Heading as="h1" tabIndex={-1}>
            Collaborative Debugging
          </Heading>
          <Text>
            Analyze approved demonstrations, track shared issues, and discuss
            fixes with your team.
          </Text>
        </div>
        <div className="debugging-connections" aria-label="Live connection state">
          <ConnectionIndicator state={listConnection} label="Issue list" />
          {selectedIssueId && (
            <ConnectionIndicator state={issueConnection} label="Selected issue" />
          )}
        </div>
      </Box>

      {liveError && (
        <p className="debugging-error" role="alert">
          Live updates: {liveError}
        </p>
      )}
      {dashboardError && (
        <p className="debugging-error" role="alert">
          {dashboardError}
        </p>
      )}

      <SummaryCards summary={summaryLoading ? null : summary} />

      <section className="debugging-panel debugging-analysis" aria-labelledby="analysis-heading">
        <div>
          <Heading id="analysis-heading" as="h2" size="md">
            Analyze a demonstration
          </Heading>
          <Text className="debugging-muted">
            Only allowlisted repository fixtures can be analyzed. Runtime
            execution remains controlled by the local backend.
          </Text>
        </div>
        <label className="debugging-field">
          <span>Approved Python demonstration</span>
          <select
            aria-label="Approved Python demonstration"
            value={selectedFile}
            onChange={(event) => setSelectedFile(event.currentTarget.value)}
          >
            <option value="">Choose a demonstration file</option>
            {RUNTIME_FILES.map((file) => (
              <option value={file} key={file}>
                {file}
              </option>
            ))}
          </select>
        </label>
        <div className="debugging-actions">
          <Button
            onClick={() => void runStaticAnalysis()}
            disabled={!canRunStatic || analysisBusy}
            loading={analysisPending === "static"}
            loadingText="Analyzing"
          >
            Run static analysis
          </Button>
          <Button
            onClick={() => void runRuntimeAnalysis()}
            disabled={!selectedFile || analysisBusy}
            loading={analysisPending === "runtime"}
            loadingText="Running approved script"
            variant="outline"
          >
            Run runtime analysis
          </Button>
        </div>
        {!canRunStatic && selectedFile && (
          <Text className="debugging-muted">
            Static analysis is available for the two sample_debug fixtures.
          </Text>
        )}
        {analysisMessage && (
          <p className="debugging-success" role="status" aria-live="polite">
            {analysisMessage}
          </p>
        )}
        {analysisError && (
          <p className="debugging-error" role="alert">
            {analysisError}
          </p>
        )}
      </section>

      <section className="debugging-issues" aria-label="Issue management">
        <div className="debugging-panel debugging-issue-browser">
          <div className="debugging-section-heading">
            <div>
              <Heading as="h2" size="md">
                Issues
              </Heading>
              <Text className="debugging-muted">
                Search applies to the currently loaded page.
              </Text>
            </div>
            <Button
              variant="outline"
              size="sm"
              onClick={() => void loadDashboard()}
              loading={issueListLoading}
              loadingText="Refreshing"
            >
              Refresh
            </Button>
          </div>

          <div className="debugging-filters">
            <label className="debugging-field">
              <span>Search loaded issues</span>
              <Input
                value={search}
                onChange={(event) => setSearch(event.currentTarget.value)}
                placeholder="Title, file, code, or description"
              />
            </label>
            <label className="debugging-field">
              <span>Filter by status</span>
              <select
                value={statusFilter}
                onChange={(event) => {
                  const value = event.currentTarget.value;
                  setStatusFilter(
                    value === "all" || isIssueStatus(value) ? value : "all",
                  );
                }}
              >
                <option value="all">All statuses</option>
                {ISSUE_STATUSES.map((status) => (
                  <option value={status} key={status}>
                    {status.replace("_", " ")}
                  </option>
                ))}
              </select>
            </label>
            <label className="debugging-field">
              <span>Filter by diagnostic type</span>
              <select
                value={typeFilter}
                onChange={(event) => setTypeFilter(event.currentTarget.value)}
              >
                <option value="all">All types</option>
                {diagnosticTypes.map((type) => (
                  <option value={type} key={type}>
                    {type}
                  </option>
                ))}
              </select>
            </label>
          </div>

          {issueListLoading && (
            <p className="debugging-muted" role="status">
              Loading issues…
            </p>
          )}
          {!issueListLoading && !dashboardError && visibleIssues.length === 0 && (
            <div className="debugging-empty" role="status">
              <Heading as="h3" size="sm">
                {issues.length === 0 ? "No issues yet" : "No matching issues"}
              </Heading>
              <Text>
                {issues.length === 0
                  ? "Run an analysis to create issues from approved demonstrations."
                  : "Change the search or filters to see other loaded issues."}
              </Text>
            </div>
          )}
          <ul className="debugging-issue-list" aria-label="Debugging issues">
            {visibleIssues.map((issue) => (
              <li key={issue.id}>
                <button
                  type="button"
                  className={`debugging-issue-item${selectedIssueId === issue.id ? " is-selected" : ""}`}
                  aria-current={selectedIssueId === issue.id ? "true" : undefined}
                  onClick={() => selectIssue(issue)}
                >
                  <span className="debugging-issue-item-title">
                    {issue.title}
                  </span>
                  <span className="debugging-issue-item-meta">
                    {issue.diagnostic_type ?? "unknown"} · {issue.status.replace("_", " ")}
                  </span>
                  <span className="debugging-issue-item-meta">
                    {issue.file ?? "No file location"}
                    {issue.line ? `:${issue.line}` : ""}
                  </span>
                </button>
              </li>
            ))}
          </ul>

          <div className="debugging-pagination">
            <Button
              variant="outline"
              size="sm"
              disabled={pageOffset === 0 || issueListLoading}
              onClick={() => setPageOffset((offset) => Math.max(0, offset - PAGE_SIZE))}
            >
              Previous
            </Button>
            <Text className="debugging-muted">
              Page {Math.floor(pageOffset / PAGE_SIZE) + 1}
            </Text>
            <Button
              variant="outline"
              size="sm"
              disabled={!hasNextPage || issueListLoading}
              onClick={() => setPageOffset((offset) => offset + PAGE_SIZE)}
            >
              Next
            </Button>
          </div>
        </div>

        <div className="debugging-detail-column">
          <IssueDetailPanel
            issue={selectedIssue}
            detailLoading={detailLoading}
            detailError={detailError}
            statusDraft={statusDraft}
            statusPending={statusPending}
            onStatusChange={setStatusDraft}
            onStatusSave={() => void updateIssueStatus()}
            explanation={explanation}
            explanationPending={explanationPending}
            explanationError={explanationError}
            onExplain={() => void requestExplanation()}
            snippets={snippets}
            comments={comments}
            snippetAuthor={snippetAuthor}
            snippetLanguage={snippetLanguage}
            snippetFilename={snippetFilename}
            snippetContent={snippetContent}
            snippetPending={snippetPending}
            snippetError={snippetError}
            onSnippetAuthorChange={setSnippetAuthor}
            onSnippetLanguageChange={setSnippetLanguage}
            onSnippetFilenameChange={setSnippetFilename}
            onSnippetContentChange={setSnippetContent}
            onSnippetSubmit={(event) => void submitSnippet(event)}
            commentAuthor={commentAuthor}
            commentBody={commentBody}
            commentPending={commentPending}
            commentError={commentError}
            onCommentAuthorChange={setCommentAuthor}
            onCommentBodyChange={setCommentBody}
            onCommentSubmit={(event) => void submitComment(event)}
          />
        </div>
      </section>
    </div>
  );
}

interface IssueDetailPanelProps {
  issue: DebuggingIssue | null;
  detailLoading: boolean;
  detailError: string;
  statusDraft: IssueStatus;
  statusPending: boolean;
  onStatusChange: (status: IssueStatus) => void;
  onStatusSave: () => void;
  explanation: AIExplanation | null;
  explanationPending: boolean;
  explanationError: string;
  onExplain: () => void;
  snippets: CodeSnippet[];
  comments: TeamComment[];
  snippetAuthor: string;
  snippetLanguage: string;
  snippetFilename: string;
  snippetContent: string;
  snippetPending: boolean;
  snippetError: string;
  onSnippetAuthorChange: (value: string) => void;
  onSnippetLanguageChange: (value: string) => void;
  onSnippetFilenameChange: (value: string) => void;
  onSnippetContentChange: (value: string) => void;
  onSnippetSubmit: (event: FormEvent<HTMLFormElement>) => void;
  commentAuthor: string;
  commentBody: string;
  commentPending: boolean;
  commentError: string;
  onCommentAuthorChange: (value: string) => void;
  onCommentBodyChange: (value: string) => void;
  onCommentSubmit: (event: FormEvent<HTMLFormElement>) => void;
}

function IssueDetailPanel(props: IssueDetailPanelProps) {
  const { issue } = props;
  if (!issue) {
    return (
      <div className="debugging-panel debugging-empty debugging-no-selection">
        <Heading as="h2" size="md">
          Select an issue
        </Heading>
        <Text>Choose an issue to see its diagnostics and team discussion.</Text>
      </div>
    );
  }

  return (
    <div className="debugging-detail-stack">
      {props.detailError && (
        <p className="debugging-error" role="alert">
          {props.detailError}
        </p>
      )}
      {props.detailLoading && (
        <p className="debugging-muted" role="status">
          Refreshing issue details…
        </p>
      )}

      <section className="debugging-panel" aria-labelledby="issue-detail-heading">
        <div className="debugging-section-heading">
          <div>
            <Heading id="issue-detail-heading" as="h2" size="md">
              Issue details
            </Heading>
            <Text className="debugging-muted">{issue.id}</Text>
          </div>
          <span className={`debugging-status debugging-status-${issue.status}`}>
            {issue.status.replace("_", " ")}
          </span>
        </div>
        <dl className="debugging-diagnostics">
          <div>
            <dt>Location</dt>
            <dd>
              {issue.file ?? "Not provided"}
              {issue.line ? `:${issue.line}` : ""}
              {issue.column ? `:${issue.column}` : ""}
            </dd>
          </div>
          <div>
            <dt>Diagnostic</dt>
            <dd>
              {issue.diagnostic_type ?? "unknown"}
              {issue.diagnostic_code ? ` · ${issue.diagnostic_code}` : ""}
            </dd>
          </div>
          <div>
            <dt>Description</dt>
            <dd>{issue.description}</dd>
          </div>
          {issue.suggested_fix && (
            <div>
              <dt>Suggested fix</dt>
              <dd>
                <pre className="debugging-code">{issue.suggested_fix}</pre>
              </dd>
            </div>
          )}
          {issue.traceback && (
            <div>
              <dt>Sanitized traceback</dt>
              <dd>
                <pre className="debugging-code debugging-traceback">
                  {issue.traceback}
                </pre>
              </dd>
            </div>
          )}
        </dl>
        <div className="debugging-status-controls">
          <label className="debugging-field">
            <span>Update status</span>
            <select
              value={props.statusDraft}
              onChange={(event) => {
                const value = event.currentTarget.value;
                if (isIssueStatus(value)) props.onStatusChange(value);
              }}
            >
              {ISSUE_STATUSES.map((status) => (
                <option value={status} key={status}>
                  {status.replace("_", " ")}
                </option>
              ))}
            </select>
          </label>
          <Button
            onClick={props.onStatusSave}
            disabled={props.statusPending || props.statusDraft === issue.status}
            loading={props.statusPending}
            loadingText="Saving"
          >
            Save status
          </Button>
        </div>
      </section>

      <AIExplanationPanel
        explanation={props.explanation}
        pending={props.explanationPending}
        error={props.explanationError}
        onExplain={props.onExplain}
      />
      <CodeSharingPanel
        snippets={props.snippets}
        author={props.snippetAuthor}
        language={props.snippetLanguage}
        filename={props.snippetFilename}
        content={props.snippetContent}
        pending={props.snippetPending}
        error={props.snippetError}
        onAuthorChange={props.onSnippetAuthorChange}
        onLanguageChange={props.onSnippetLanguageChange}
        onFilenameChange={props.onSnippetFilenameChange}
        onContentChange={props.onSnippetContentChange}
        onSubmit={props.onSnippetSubmit}
      />
      <TeamDiscussionPanel
        comments={props.comments}
        author={props.commentAuthor}
        body={props.commentBody}
        pending={props.commentPending}
        error={props.commentError}
        onAuthorChange={props.onCommentAuthorChange}
        onBodyChange={props.onCommentBodyChange}
        onSubmit={props.onCommentSubmit}
      />
    </div>
  );
}

function AIExplanationPanel({
  explanation,
  pending,
  error,
  onExplain,
}: {
  explanation: AIExplanation | null;
  pending: boolean;
  error: string;
  onExplain: () => void;
}) {
  return (
    <section className="debugging-panel" aria-labelledby="ai-explanation-heading">
      <div className="debugging-section-heading">
        <div>
          <Heading id="ai-explanation-heading" as="h2" size="md">
            AI explanation
          </Heading>
          {explanation?.provider === "mock" && (
            <p className="debugging-mock-note">
              Mock mode: this sample explanation may be generic and is not a
              verified diagnosis.
            </p>
          )}
        </div>
        <Button
          onClick={onExplain}
          disabled={pending}
          loading={pending}
          loadingText="Explaining"
        >
          Explain error
        </Button>
      </div>
      {error && (
        <p className="debugging-error" role="alert">
          {error}
        </p>
      )}
      {explanation && (
        <div className="debugging-explanation" aria-live="polite">
          <p className="debugging-mock-note">
            Provider: {explanation.provider} ·{" "}
            {formatTimestamp(explanation.generated_at)}
          </p>
          <Text>
            <strong>Root cause:</strong> {explanation.root_cause}
          </Text>
          <Text>
            <strong>Plain-English explanation:</strong>{" "}
            {explanation.explanation}
          </Text>
          <Text>
            <strong>Suggested fix:</strong> {explanation.suggested_fix}
          </Text>
          {explanation.prevention_tips.length > 0 && (
            <div>
              <Text as="strong">Prevention tips</Text>
              <ul>
                {explanation.prevention_tips.map((tip, index) => (
                  <li key={`${index}-${tip}`}>{tip}</li>
                ))}
              </ul>
            </div>
          )}
        </div>
      )}
    </section>
  );
}

function CodeSharingPanel({
  snippets,
  author,
  language,
  filename,
  content,
  pending,
  error,
  onAuthorChange,
  onLanguageChange,
  onFilenameChange,
  onContentChange,
  onSubmit,
}: {
  snippets: CodeSnippet[];
  author: string;
  language: string;
  filename: string;
  content: string;
  pending: boolean;
  error: string;
  onAuthorChange: (value: string) => void;
  onLanguageChange: (value: string) => void;
  onFilenameChange: (value: string) => void;
  onContentChange: (value: string) => void;
  onSubmit: (event: FormEvent<HTMLFormElement>) => void;
}) {
  return (
    <section className="debugging-panel" aria-labelledby="code-sharing-heading">
      <Heading id="code-sharing-heading" as="h2" size="md">
        Shared code
      </Heading>
      <form onSubmit={onSubmit}>
        <Stack gap="3" mt="3">
          <div className="debugging-form-grid">
            <label className="debugging-field">
              <span>Author</span>
              <Input
                value={author}
                onChange={(event) => onAuthorChange(event.currentTarget.value)}
                maxLength={100}
                required
              />
            </label>
            <label className="debugging-field">
              <span>Language</span>
              <select
                value={language}
                onChange={(event) => onLanguageChange(event.currentTarget.value)}
              >
                {CODE_LANGUAGES.map((value) => (
                  <option value={value} key={value}>
                    {value}
                  </option>
                ))}
              </select>
            </label>
          </div>
          <label className="debugging-field">
            <span>Filename</span>
            <Input
              value={filename}
              onChange={(event) => onFilenameChange(event.currentTarget.value)}
              maxLength={255}
              required
            />
          </label>
          <label className="debugging-field">
            <span>Code</span>
            <Textarea
              value={content}
              onChange={(event) => onContentChange(event.currentTarget.value)}
              maxLength={20_000}
              rows={5}
              className="debugging-code-input"
              required
            />
          </label>
          <Button
            type="submit"
            disabled={pending}
            loading={pending}
            loadingText="Sharing snippet"
          >
            Share snippet
          </Button>
        </Stack>
      </form>
      {error && (
        <p className="debugging-error" role="alert">
          {error}
        </p>
      )}
      {snippets.length === 0 ? (
        <p className="debugging-muted">No code snippets have been shared.</p>
      ) : (
        <ul className="debugging-related-list" aria-label="Shared code snippets">
          {snippets.map((snippet) => (
            <li className="debugging-related-item" key={snippet.id}>
              <div className="debugging-section-heading">
                <strong>{snippet.filename}</strong>
                <span className="debugging-muted">
                  {snippet.language} · {snippet.author} ·{" "}
                  {formatTimestamp(snippet.created_at)}
                </span>
              </div>
              <pre className="debugging-code">{snippet.content}</pre>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

function TeamDiscussionPanel({
  comments,
  author,
  body,
  pending,
  error,
  onAuthorChange,
  onBodyChange,
  onSubmit,
}: {
  comments: TeamComment[];
  author: string;
  body: string;
  pending: boolean;
  error: string;
  onAuthorChange: (value: string) => void;
  onBodyChange: (value: string) => void;
  onSubmit: (event: FormEvent<HTMLFormElement>) => void;
}) {
  return (
    <section className="debugging-panel" aria-labelledby="discussion-heading">
      <Heading id="discussion-heading" as="h2" size="md">
        Team discussion
      </Heading>
      <form onSubmit={onSubmit}>
        <Stack gap="3" mt="3">
          <label className="debugging-field">
            <span>Author</span>
            <Input
              value={author}
              onChange={(event) => onAuthorChange(event.currentTarget.value)}
              maxLength={100}
              required
            />
          </label>
          <label className="debugging-field">
            <span>Comment</span>
            <Textarea
              value={body}
              onChange={(event) => onBodyChange(event.currentTarget.value)}
              maxLength={5_000}
              rows={3}
              required
            />
          </label>
          <Button
            type="submit"
            disabled={pending}
            loading={pending}
            loadingText="Posting comment"
          >
            Post comment
          </Button>
        </Stack>
      </form>
      {error && (
        <p className="debugging-error" role="alert">
          {error}
        </p>
      )}
      {comments.length === 0 ? (
        <p className="debugging-muted">No comments yet.</p>
      ) : (
        <ol className="debugging-related-list" aria-label="Team comments">
          {comments.map((comment) => (
            <li className="debugging-related-item" key={comment.id}>
              <div className="debugging-section-heading">
                <strong>{comment.author ?? "Teammate"}</strong>
                <time dateTime={comment.created_at}>
                  {formatTimestamp(comment.created_at)}
                </time>
              </div>
              <p className="debugging-comment-text">{comment.body}</p>
            </li>
          ))}
        </ol>
      )}
    </section>
  );
}
