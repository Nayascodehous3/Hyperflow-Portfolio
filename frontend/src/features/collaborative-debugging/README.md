# Collaborative Debugging

## Overview

The collaborative debugging workspace combines saved issue diagnostics,
approved local analysis demonstrations, team discussion, and WebSocket
notifications. The page component is implemented independently of the
application route so it can be connected after Leah approves replacing the
existing `CollaborativeDebuggingPage.tsx` placeholder.

The workspace uses live backend responses; it does not contain production
issue fixtures or simulate successful writes.

## Functionality

- Database-backed total, status, and resolution-rate statistics.
- Static analysis of the two approved `sample_debug_*` demonstration files.
- Runtime analysis controls for the backend's approved fixture list. Execution
  remains disabled unless the local backend is explicitly configured.
- Issue details, sanitized traceback, diagnostic code, suggested fix, status
  updates, current-page search/status/type filters, and pagination.
- On-demand AI explanations. The UI labels responses from the current `mock`
  provider as examples, not diagnoses.
- Plain-text code snippets and team comments with validation and timestamps.
- Issue-list and issue-specific WebSocket connection indicators, event
  de-duplication, bounded automatic reconnection, and REST recovery.
- Responsive layouts, keyboard-focus styling, announced status/error
  messages, loading states, and empty states.

## Architecture

- `DebuggingWorkspace.tsx` composes analysis controls, the issue dashboard and
  list, issue details, AI explanations, code sharing, and discussion.
- `debugging-workspace.css` uses the existing dark-theme custom properties and
  responsive breakpoints without changing the global theme.
- HTTP operations reuse `frontend/src/features/debugging/api.ts`; runtime
  validation and response types reuse `types.ts`; reconnecting sockets reuse
  `websocket.ts`.
- Issue-list events trigger a dashboard/list refresh. Issue-specific events
  update the selected issue, comments, or snippets by ID. After reconnect, the
  client fetches the summary, issue page, selected issue, comments, and
  snippets again.
- Search and status/type filters apply to the currently loaded 50-item page.
  The client requests one additional record to determine whether another page
  exists; the extra record is not displayed.

## Setup

Install the repository's existing backend and frontend dependencies using its
normal development setup. No feature-specific packages are required.

Run the backend and frontend in separate PowerShell terminals from the
repository root:

```powershell
Push-Location .\backend
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

```powershell
Push-Location .\frontend
npm.cmd run dev -- --host 127.0.0.1 --port 5173
```

Keep the backend bound to loopback. The existing app route remains a
placeholder until its owner approves the page replacement; see
**Team integration dependencies**.

### Environment variables

| Variable | Default | Purpose |
| --- | --- | --- |
| `VITE_DEBUGGING_API_BASE_URL` | `http://127.0.0.1:8000` | Frontend API and WebSocket base URL. |
| `HYPERFLOW_DATABASE_PATH` | Backend-defined SQLite location | Select an isolated database for demos or tests. |
| `HYPERFLOW_WORKSPACE_ROOT` | Backend-resolved workspace root | Root used to resolve approved demonstration paths. |
| `HYPERFLOW_ENABLE_LOCAL_RUNTIME_ANALYSIS` | Disabled | Must be explicitly set to `true` to enable local runtime analysis. |
| `HYPERFLOW_RUNTIME_TIMEOUT_SECONDS` | Backend default | Maximum runtime-analysis subprocess duration. |
| `HYPERFLOW_ANALYSIS_TIMEOUT_SECONDS` | Backend default | Static-analysis timeout. |
| `HYPERFLOW_MAX_FILE_SIZE_BYTES` | Backend default | Analyzer input size limit. |
| `HYPERFLOW_WS_ALLOWED_ORIGINS` | Localhost origins on ports 3000 and 5173 | Exact-match browser-origin allowlist for WebSockets. |
| `HYPERFLOW_WS_ALLOW_MISSING_ORIGIN` | `false` | Whether trusted non-browser WebSocket clients may omit `Origin`. |

Runtime analysis is disabled by default. To enable it for a local
demonstration only, set `HYPERFLOW_ENABLE_LOCAL_RUNTIME_ANALYSIS=true` in the
backend terminal and keep the listener on `127.0.0.1`. The frontend cannot
enable execution, submit arbitrary source, or choose arbitrary commands.

## API endpoints

The frontend uses these existing backend routes:

| Method | Route | Purpose |
| --- | --- | --- |
| `GET` | `/api/issues/summary` | Database-wide dashboard statistics. |
| `GET` | `/api/issues?limit=&offset=&status=&diagnostic_type=` | Paginated issue list and optional server-side filters. |
| `GET` | `/api/issues/{issue_id}` | Load issue details. |
| `PATCH` | `/api/issues/{issue_id}` | Update issue status. |
| `POST` | `/api/debugging/analyze/static` | Analyze an approved static-analysis fixture. |
| `POST` | `/api/debugging/analyze/runtime` | Run an approved runtime fixture when explicitly enabled. |
| `POST` | `/api/issues/{issue_id}/explain` | Request an on-demand explanation; currently mock-only. |
| `GET`, `POST` | `/api/issues/{issue_id}/snippets` | List or share plain-text code snippets. |
| `GET`, `POST` | `/api/issues/{issue_id}/comments` | List or post team comments. |

Snippet, comment, and issue data is persisted by the backend. The backend
validates inputs and sanitizes issue tracebacks; the UI renders returned text
as inert React text.

## WebSocket events

- `WS /api/issues/ws`: `issue.created` and `issue.updated`; list-channel
  payloads contain only issue ID, status, and timestamps.
- `WS /api/issues/{issue_id}/ws`: `issue.created`, `issue.updated`,
  `comment.created`, and `snippet.created`.

Events are emitted after database writes commit. The client de-duplicates
issue-related items by ID, reconnects with bounded backoff, and refetches REST
state after reconnect so missed events are recovered.

## Testing

From `frontend`, run:

```powershell
npm.cmd run build
npm.cmd test
node --test src/features/collaborative-debugging/DebuggingWorkspace.test.mjs
```

The feature test uses the existing Node test runner, JSDOM, Vite's current
TypeScript/TSX transform, and the installed Chakra provider. It covers
pagination boundaries, search/status/type filters, status-draft and status
update behavior, approved-file analysis controls, analysis loading/results and
errors, backend failures, mock labels, whitespace validation, duplicate
pending submissions, duplicate WebSocket events, reconnect recovery, and
inert rendering of shared text. It uses API and WebSocket doubles; it does not
replace loopback integration testing.

From the repository root, run backend regression tests and scoped Ruff checks:

```powershell
python -m pytest -q
ruff check backend/app/debugging tests
```

For endpoint and live-collaboration checks, use an isolated
`HYPERFLOW_DATABASE_PATH`, bind the backend to `127.0.0.1`, and keep runtime
execution disabled except for a separately approved local demonstration.
The WebSocket allowlist must include the exact frontend origin.

Jest is not configured in the current frontend. Do not install dependencies
or change shared test configuration for this feature without group approval.
When approved, use one Jest setup with `jest-environment-jsdom` and React
Testing Library, a TypeScript/TSX transform, and mappings for the existing
Vite `@/` alias and CSS imports. Avoid maintaining a parallel Jest and
Node-test configuration.

## Demonstration

1. Start the loopback backend and frontend as shown above.
2. After the page placeholder is connected, open Collaborative Debugging.
3. Run static analysis on `demo_fixtures/sample_debug_error.py`; inspect the
   detected issues and rerun to see duplicate counts.
4. Select an issue, change its status, and request an AI explanation. Treat a
   response labeled `mock` as generic example content, not a diagnosis.
5. Share a snippet and post a comment. Open the issue from another browser tab
   to observe live discussion and status updates.
6. To demonstrate runtime analysis, enable the backend setting explicitly in
   a local-only environment and choose only an approved fixture.

## Troubleshooting

- **Backend unavailable:** check that Uvicorn is listening on
  `127.0.0.1:8000`, and confirm `VITE_DEBUGGING_API_BASE_URL`.
- **WebSocket rejected:** check that `HYPERFLOW_WS_ALLOWED_ORIGINS` includes
  the exact page origin and that missing-origin connections remain disabled
  for browser clients.
- **Runtime analysis returns disabled:** this is the default. Enable it only
  for a local demonstration; there is intentionally no frontend toggle.
- **No static-analysis button:** static analysis is restricted to the two
  `sample_debug_*` fixtures.
- **No matching issues:** search and filters apply only to the current
  backend-loaded page. Clear filters or change pages.
- **React script-element warning:** the existing dark-mode provider uses
  `next-themes`, which injects a bootstrap script. The debugging workspace
  itself does not render a script element; coordinate any provider change
  with its owner.
- **Vite chunk-size advisory:** the current production entry reports a chunk
  above 500 kB. The debugging workspace is not imported by the existing
  placeholder route, so that advisory is not caused by this feature. Consider
  route-level lazy loading after the page integration is approved rather than
  changing the shared Vite configuration here.

## Security restrictions

- Bind the unauthenticated backend to loopback; do not expose it publicly.
- Runtime execution stays disabled unless explicitly enabled by the local
  backend operator. Only reviewed repository demonstration files are allowed;
  the endpoint accepts no source code, arguments, or shell commands.
- Runtime isolation and loopback/origin checks are not a security sandbox or
  authentication system.
- Shared snippets are plain text and are never executed. Tracebacks, comments,
  snippets, issue descriptions, and explanations are rendered as text rather
  than HTML.
- The AI explanation endpoint is currently mock-only; generic mock output is
  not a verified diagnosis.

## Known limitations and team dependencies

- Search and status/type filters cover the current page only.
- The backend has no authentication or issue-level authorization; do not use
  this feature on a public listener.
- Mock AI explanations may be unrelated to the stored issue.
- The page is not wired into application navigation yet. Leah's approval is
  required before replacing `CollaborativeDebuggingPage.tsx`.
- Jest dependencies/configuration and shared route/theme files remain
  untouched pending group approval.
- Multi-worker WebSocket delivery needs shared pub/sub; use one backend worker
  for local demonstrations.
