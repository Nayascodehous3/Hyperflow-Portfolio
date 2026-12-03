# Framework-independent debugging frontend utilities

This folder contains typed browser REST and WebSocket utilities. It does not
include React components, a React entry point, a navigation route, a package
manifest, or frontend dependencies. Coordinate those shared pieces with Member
1 before integrating the utilities.

## REST client

`types.ts` defines the current debugging API request/response structures and
runtime guards. `api.ts` exports `createDebuggingApi()` and these operations:

- `listIssues()` — `GET /api/issues`
- `createIssue()` — `POST /api/issues`
- `analyzeStatic()` — `POST /api/debugging/analyze/static`
- `analyzeRuntime()` — `POST /api/debugging/analyze/runtime`
- `getIssue()` — `GET /api/issues/{issue_id}`
- `updateIssue()` — `PATCH /api/issues/{issue_id}`
- `listSnippets()` and `createSnippet()`
- `listComments()` and `createComment()`
- `explainIssue()` — `POST /api/issues/{issue_id}/explain`

`createIssue()` accepts both `201 Created` for a new issue and `200 OK` when
the backend returns an existing issue with the same diagnostic fingerprint.

Example use from a future React hook or event handler:

```ts
import { createDebuggingApi } from "./api";
import { createIssueWebSocket } from "./websocket";

const api = createDebuggingApi({ port: 8001 });
const controller = new AbortController();

const result = await api.listIssues(
  { status: "open", limit: 100 },
  { signal: controller.signal },
);

const issue = result.issues[0];
if (issue) {
  const socket = createIssueWebSocket(issue.id, {
    port: 8001,
    onStateChange: (state) => console.log("Connection:", state),
    onEvent: (event) => console.log("Refresh from event:", event.type),
    onReconnected: async () => {
      await Promise.all([
        api.getIssue(issue.id),
        api.listComments(issue.id),
        api.listSnippets(issue.id),
      ]);
    },
  });
  socket.connect();

  // On component cleanup:
  socket.dispose();
}
```

The default backend URL is `http://127.0.0.1:8000`. Configure another host with
`baseUrl`, or override the port directly with `port: 8001`. The client accepts
only HTTP(S) base URLs without embedded credentials, query strings, or hashes.
It uses the browser Fetch API, encodes path parameters, sends no credentials or
API keys, and does not retry writes. Requests accept an `AbortSignal` and have
a 15-second default timeout (45 seconds for `analyzeStatic()`); configured
timeouts are bounded at 120 seconds. `analyzeRuntime()` uses a 60-second
default timeout, exceeding the backend analyzer's 30-second default execution
limit. If the backend execution timeout is configured higher, pass a larger
per-request timeout within the existing 120-second maximum.
HTTP responses and important response fields are checked at runtime. Failed
requests reject with typed HTTP, timeout, cancellation, transport, or protocol
errors.

The client mirrors backend validation limits: issue-list limits are 1–100 with
a non-negative offset (defaults 100 and 0); snippet/comment limits are 1–100
with offsets from 0 to 1,000,000 (defaults 50 and 0). List responses are
paginated and have no total-count metadata; do not label a page's array length
as a dashboard-wide count. `getIssueSummary()` retrieves database-wide counts
and a `resolution_rate` fraction from 0 to 1. Its proposed semantics count
both `resolved` and `closed` issues as resolved, pending team approval.

`analyzeStatic({ file })` accepts only
`demo_fixtures/sample_debug_clean.py` or
`demo_fixtures/sample_debug_error.py`. It validates the exact response shape
and count consistency at runtime, uses a 45-second default timeout, and does
not retry. A caller-provided request timeout or explicitly configured client
timeout is honored within the existing 120-second maximum. Cancellation and
HTTP/protocol errors use the same safe error classes as other requests.

After a successful analysis, a future UI should refresh both `listIssues()`
and `getIssueSummary()`. It can also refetch on the issue-list WebSocket's
`issue.created` event; do not infer dashboard totals from an event payload.
Repeated analyses may return existing issues without changing their status.

The backend validates issue titles (1–200 characters), descriptions
(1–10,000), diagnostic type/code (at most 100 each), relative filenames (at
most 1,024), suggested fixes (at most 20,000), documentation URLs (at most
2,048 and HTTP(S)), and tracebacks (at most 20,000). Snippet author, language,
filename, and content limits are 100, 50, 255, and 20,000 characters.
Comments require an author up to 100 characters and a non-whitespace body up
to 5,000 characters. The backend remains authoritative for blank-text,
sensitive-content, and relative-path validation; clients must display its
safe validation errors rather than assuming TypeScript types enforce these
rules.

The static analysis method invokes only the backend's Ruff analyzer against
the two approved demonstration fixtures. Ruff does not execute the analyzed
Python file, and suggested fixes are never applied.

`analyzeRuntime({ file })` accepts only the 13 demonstration filenames in the
backend runtime analyzer's existing allowlist. It sends only the filename;
there is no API for submitting source code or command-line arguments. A
completed execution returns `outcome: "completed"` and no issue. A captured
exception returns `outcome: "runtime_error"` with the sanitized persisted
issue, plus `issue_created` to distinguish a new issue from a duplicate.
Standard output is not returned. Infrastructure failures reject with the
existing typed HTTP, timeout, cancellation, transport, or protocol errors.
Requests are not retried; caller cancellation and explicit per-request timeout
overrides are supported.

Runtime analysis is disabled by default. It requires the backend setting
`HYPERFLOW_ENABLE_LOCAL_RUNTIME_ANALYSIS=true` and a loopback client. The
backend must also bind Uvicorn to `127.0.0.1`; do not expose this endpoint
publicly. This local-demo control is not authentication, and Python isolated
mode is not a security sandbox. After a new runtime issue, a future UI should
refresh `listIssues()` and `getIssueSummary()`; duplicate errors do not create
another issue or WebSocket event, while a clean execution does not change
dashboard counts.

## WebSocket client

`websocket.ts` exports `createIssueListWebSocket()` for
`/api/issues/ws` and `createIssueWebSocket(issueId, ...)` for
`/api/issues/{issue_id}/ws`. The URL is derived from the same HTTP(S) backend
configuration (`http` becomes `ws`, `https` becomes `wss`). Runtime validation
respects the distinct event payloads:

- The issue-list channel receives only `issue.created` and `issue.updated`
  with `id`, `status`, `created_at`, and `updated_at`.
- The issue channel receives `issue.created` and `issue.updated` with the full
  issue response, and `comment.created` / `snippet.created` with their
  corresponding response shapes.

For a future dashboard, subscribe to the issue-list channel and refetch
`getIssueSummary()` after `issue.created` or `issue.updated`; do not try to
derive counts from an individual event. Refetch in `onReconnected` as well,
because WebSocket notifications are not replayed after a disconnect. Debounce
bursts if needed and dispose the socket with the dashboard view.

The client reports `connecting`, `connected`, `reconnecting`, `disconnected`,
and `disposed` states. It retries unexpected disconnects at bounded exponential
delays (500 ms base, capped at 15 seconds) for at most 8 attempts by default.
Call `disconnect()` to stop and later reconnect the same client, or
`dispose()` to clean up permanently. `onReconnected` runs after a successful
reconnection so the UI can refetch REST state. The client never resends
mutations. Events are notifications, not a durable event log; after a reconnect
fetch the issue list or issue details and its comments/snippets, then reconcile
records by ID. Malformed or unexpected events are dropped and reported through
`onError`.

## Safety and integration limits

Render descriptions, tracebacks, suggested fixes, snippets, comments, and AI
responses as inert text (for example, ordinary React text nodes and `<pre>`).
Do not use `dangerouslySetInnerHTML`, execute shared code, or treat WebSocket
payloads as commands.

The current AI explanation endpoint is mock-only. Its mock service returns a
canned ML example that may not explain the selected issue. The response is
typed with `provider: "mock"`; show a clear warning and do not present it as a
verified diagnosis. This frontend makes no external AI-provider calls and
contains no provider credentials.

The backend HTTP CORS middleware currently permits all origins. WebSocket
origin validation is separate: its defaults allow localhost ports 3000 and
5173, and other browser origins need an explicit
`HYPERFLOW_WS_ALLOWED_ORIGINS` configuration. A VS Code webview origin is not
included by default and its Content Security Policy must also allow the
backend connection. Coordinate any extension-specific origin policy with the
backend owner; do not use a wildcard or treat Origin as authentication.

Authentication and issue-level authorization are not implemented. Anyone who
can reach the API and knows an issue ID may read or update associated data.
Keep local demonstrations bound to loopback and do not deploy this API
publicly without access control.

## Member 1 integration and testing

Member 1 owns the shared React/Chakra application shell, package setup,
navigation, and initial VS Code extension work. Before adding components,
coordinate the supported React/Chakra versions, application route, API base
URL configuration, shared error/loading patterns, and the extension/webview
approach. These utilities intentionally do not create or modify any of that
infrastructure.

Jest and frontend dependencies are not configured in the current repository.
Once Member 1 approves the frontend toolchain, add tests using its selected
runner for URL construction, query bounds, cancellation/timeouts, HTTP and
runtime response validation, WebSocket event-channel validation, reconnect
limits, disposal, and REST recovery callbacks. Component tests should cover
loading, empty, and error states and verify that untrusted content remains
inert. Keep test fixtures out of production UI; use the temporary-database
backend for integration tests.

### Behavioral verification coverage

The framework-independent utilities have been exercised with temporary
TypeScript 5.9.3 compilation output and Node's built-in `node:test` runner;
the temporary scripts and compiled files are not retained in the repository.
Coverage includes issue CRUD and duplicate creation, snippet/comment
creation and paginated retrieval, mock explanations, HTTP 404/422 handling,
malformed JSON and response-shape errors, request cancellation and timeout,
and confirmation that failed writes are not retried. WebSocket coverage
includes issue-list `issue.created`/`issue.updated` events, issue-specific
events, payload validation, reconnect/disposal/retry limits, and recovery
after a disconnect by refetching changed issue, comment, and snippet data
through REST. The recovery test deliberately changes backend state while its
socket test double is disconnected, then verifies that the reconnect callback
fetches that missed state. The loopback integration server used a temporary
SQLite database, the default allowed browser origin, and mock AI mode.

To reproduce these checks before Jest is available, compile the three
TypeScript modules to a temporary CommonJS directory with TypeScript 5.9.3,
then run a temporary Node test script with `node --test`. Start the backend
bound to `127.0.0.1` with `HYPERFLOW_DATABASE_PATH` pointing to a temporary
database, leave `HYPERFLOW_WS_ALLOW_MISSING_ORIGIN` disabled, and keep AI
provider credentials unset so explanations remain mock-only. Use an allowed
origin such as `http://localhost:3000` for WebSocket connections. Controlled
fetch and socket doubles cover malformed responses, retry behavior, and
missed-event recovery; the HTTP and list-channel WebSocket checks use the
loopback backend. When Member 1's shared Jest configuration is ready, port
these assertions into its existing test setup rather than adding a second
frontend test framework or permanent dependencies.
