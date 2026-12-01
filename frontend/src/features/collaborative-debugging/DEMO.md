# Collaborative Debugging Demonstration

This guide demonstrates the Member 5 collaborative debugging work using the
local backend and its approved repository fixtures. The backend has no
authentication: keep it bound to loopback and never expose it to a network.
Runtime analysis is disabled by default and must only be enabled for this
local demonstration.

## What is verified and what still needs integration

**Verified in isolated local testing:** API-backed issue summaries; approved
static and runtime analysis; duplicate detection; issue status persistence;
snippet and comment persistence; mock-mode explanation labeling; two-client
WebSocket updates; reconnection and REST recovery; and responsive workspace
layouts.

**Integration gate:** `CollaborativeDebuggingPage.tsx` still renders Leah's
placeholder. The workspace is not available from the default application
navigation until Leah approves connecting it. The workspace itself was tested
against a real loopback backend, but its route-level presentation in the
integrated app still requires that approval. Until then, use the Swagger
fallback below for API demonstrations. Do not imply that Swagger demonstrates
the React interface or WebSocket behavior.

The approved runtime fixtures are fixed repository files. This API does not
accept arbitrary Python source, command-line arguments, or shell commands.
Shared snippets are saved as text; they are never executed.

## Prerequisites

- Windows PowerShell.
- A checkout of this repository at `C:\Users\JGill\hyperflow` (adjust `$Repo`
  in the commands if it is elsewhere).
- The repository Python virtual environment at `.venv\Scripts\python.exe`,
  with backend dependencies installed, including Uvicorn and the WebSocket
  protocol package `websockets`.
- Node.js matching the frontend's declared engine (`^20.19.0` or
  `>=22.12.0`) and npm.
- Frontend packages installed from `frontend\package-lock.json`.
- A modern browser. Two tabs or windows are needed for the browser-based
  collaboration segment after route integration.

Check the local tools before the presentation:

```powershell
$Repo = "C:\Users\JGill\hyperflow"
$Python = Join-Path $Repo ".venv\Scripts\python.exe"
Test-Path -LiteralPath $Python
node --version
npm.cmd --version
```

`Test-Path` should return `True`. If the Python WebSocket package is missing,
install it into this repository's virtual environment before the demo:

```powershell
& $Python -m pip install websockets
```

If frontend dependencies are not installed, install the locked dependencies
from the frontend folder:

```powershell
Set-Location (Join-Path $Repo "frontend")
npm.cmd ci
```

## Prepare an isolated database and start the services

Use one PowerShell terminal for the backend. A unique database file in the
user's temporary directory keeps this demonstration separate from the normal
application database. Keep this terminal open: the generated path is also
needed if the backend is restarted to enable runtime analysis.

```powershell
$Repo = "C:\Users\JGill\hyperflow"
$Python = Join-Path $Repo ".venv\Scripts\python.exe"
$DemoDb = Join-Path $env:TEMP ("hyperflow-debugging-demo-" + [guid]::NewGuid().ToString("N") + ".sqlite3")
$env:HYPERFLOW_DATABASE_PATH = $DemoDb
$env:HYPERFLOW_WORKSPACE_ROOT = $Repo
$env:HYPERFLOW_WS_ALLOWED_ORIGINS = "http://127.0.0.1:5173,http://localhost:5173"
Remove-Item Env:HYPERFLOW_ENABLE_LOCAL_RUNTIME_ANALYSIS -ErrorAction SilentlyContinue

& $Python -m uvicorn app.main:app --app-dir (Join-Path $Repo "backend") --host 127.0.0.1 --port 8000 --ws websockets
```

The first request initializes the SQLite schema. Do not set the runtime
enable flag yet. Confirm the API responds at
`http://127.0.0.1:8000/docs`.

Use a second PowerShell terminal for the frontend:

```powershell
$Repo = "C:\Users\JGill\hyperflow"
Set-Location (Join-Path $Repo "frontend")
$env:VITE_DEBUGGING_API_BASE_URL = "http://127.0.0.1:8000"
npm.cmd run dev -- --host 127.0.0.1 --port 5173
```

Open `http://127.0.0.1:5173/`. Until the page integration is approved, this
will show the existing application placeholder, not the debugging workspace.
Use the Swagger fallback in that state.

## Demonstration sequence

Perform the workspace steps below after the approved page integration is
available. Steps explicitly marked **Swagger fallback** can be performed
before that integration. Results are descriptions of verified behavior, not
hard-coded demo data.

### 1. Static error detection

1. In Collaborative Debugging, select
   `demo_fixtures/sample_debug_error.py`.
2. Select **Run static analysis**.
3. Inspect the returned issue and its file/line details.

**Expected:** Ruff reports undefined-name diagnostics in this deliberately
incorrect fixture. The backend persists the detected issue or issues and
updates dashboard statistics. Exact diagnostic totals depend on the active
Ruff version and configuration.

**Swagger fallback:** In `/docs`, call
`POST /api/debugging/analyze/static` with:

```json
{"file": "demo_fixtures/sample_debug_error.py"}
```

The response includes `diagnostics_found`, `new_issue_count`,
`existing_issue_count`, and the persisted `issues`.

### 2. Runtime error detection (explicit local opt-in)

Runtime execution is intentionally disabled by default. To enable it, stop
the backend with `Ctrl+C` in its terminal. In that same terminal, keep the
same `$DemoDb`, `$Repo`, and WebSocket origin variables, then set the flag and
restart on loopback:

```powershell
$env:HYPERFLOW_ENABLE_LOCAL_RUNTIME_ANALYSIS = "true"
& $Python -m uvicorn app.main:app --app-dir (Join-Path $Repo "backend") --host 127.0.0.1 --port 8000 --ws websockets
```

In the workspace, select `demo_fixtures/sample_debug_error.py` and choose
**Run runtime analysis**.

**Expected:** The approved script raises a `NameError` because
`correct_predictions` and `total_predictions` are undefined in its function.
The API returns a sanitized `runtime_error` issue with the approved relative
file and line, persists it, and updates the dashboard. It does not return
arbitrary source, accept a command, or run submitted code.

**Swagger fallback:** Call `POST /api/debugging/analyze/runtime` with:

```json
{"file": "demo_fixtures/sample_debug_error.py"}
```

The API should return `outcome: "runtime_error"` and an issue. If the server
was not restarted with the opt-in flag, `503` (disabled) is the expected
response; that is the safe default, not a failure of the safeguard.

### 3. Duplicate issue prevention

Run static analysis on `sample_debug_error.py` again. Then run the same
runtime fixture again.

**Expected:** Existing diagnostics are reported as duplicates rather than
creating additional issue rows. The runtime response has
`issue_created: false` for an already-known fingerprint and returns the
existing issue ID. Existing status is preserved, and no duplicate
`issue.created` event is sent.

### 4. Issue status management

Select one of the returned issues, change its status to **In progress**, and
save. Then change it to **Resolved** and save.

**Expected:** The selected issue shows the saved status. Dashboard counts
reflect the changes, and the resolution rate increases when an issue becomes
resolved or closed. Repeating an analysis does not reset that status.

### 5. Code sharing

With an issue selected, submit a snippet with a non-empty author, language,
relative filename, and code. For example:

```python
def calculate_accuracy(correct_predictions, total_predictions):
    return correct_predictions / total_predictions


print(calculate_accuracy(85, 100))
```

**Expected:** The snippet is stored and displayed with its author, language,
and filename. Its formatting is retained. The snippet is plain text and is
not executed. Avoid including secrets or private source in a demo snippet.

### 6. Team discussion

With the same issue selected, enter an author and a non-blank comment, then
submit it.

**Expected:** The comment appears in the issue discussion with a timestamp and
persists after reload. Whitespace-only input is rejected.

### 7. Real-time collaboration with two clients

After the workspace is connected to navigation:

1. Open Collaborative Debugging in two browser tabs at the same origin.
2. Select the same issue in both clients and wait until both connection
   indicators report `connected`.
3. In client A, update the status, post a comment, or share a snippet.
4. Observe client B without refreshing.

**Expected:** The other client receives issue, comment, or snippet updates;
issue/dashboard state is refreshed as appropriate. After a temporary backend
restart, the connection indicator transitions through reconnecting and the
client recovers missed REST state after reconnect.

The React workspace's cross-client updates, reconnection, and REST recovery
were verified locally. They are not accessible through the default app route
until the placeholder integration is approved.

### 8. AI explanation panel

Select an issue and choose **Explain error**.

**Expected:** The panel labels the provider as `mock`. Current output is
canned example content and may not describe the selected issue. It is **not**
a diagnosis, verified root cause, or evidence that a live model was called.
Do not present the mock text as real model results.

### 9. Correct the example and test an approved corrected fixture

The API only runs reviewed fixture paths; do not edit or replace the approved
error fixture during the demo. Show the correction as a shared code snippet
or describe the change: pass the counts into the function instead of
referencing undefined names. The repository's separately approved
`demo_fixtures/sample_debug_clean.py` contains this corrected call:

```python
def calculate_accuracy(correct_predictions, total_predictions):
    return correct_predictions / total_predictions


print(calculate_accuracy(85, 100))
```

Select `demo_fixtures/sample_debug_clean.py` and run runtime analysis.

**Expected:** The approved corrected fixture completes successfully, prints
`0.85` when run directly, and returns `outcome: "completed"` with
`issue: null` and `issue_created: false`. The API does not create an issue
for a successful run. This demonstrates the corrected approved fixture; it
does not execute the snippet submitted to code sharing.

When finished with runtime analysis, stop the backend with `Ctrl+C` and
disable the opt-in in that terminal:

```powershell
Remove-Item Env:HYPERFLOW_ENABLE_LOCAL_RUNTIME_ANALYSIS -ErrorAction SilentlyContinue
```

Do not leave a runtime-enabled backend running after the demonstration.

## Swagger API backup

FastAPI's Swagger UI is available at `http://127.0.0.1:8000/docs` even when
the React page is not yet integrated. It can demonstrate the HTTP workflows,
but it does not demonstrate the React UI, browser reconnection, or WebSocket
events.

1. Call `GET /api/issues/summary` to show the isolated database's current
   counts.
2. Call `POST /api/debugging/analyze/static` using the request from Step 1.
3. Call `GET /api/issues` and copy an issue ID from the response.
4. Call `PATCH /api/issues/{issue_id}` with:

   ```json
   {"status": "in_progress"}
   ```

5. Call `POST /api/issues/{issue_id}/snippets` with:

   ```json
   {
     "author": "Member 5",
     "language": "python",
     "filename": "demo/correction.py",
     "content": "def calculate_accuracy(correct_predictions, total_predictions):\n    return correct_predictions / total_predictions\n"
   }
   ```

6. Call `POST /api/issues/{issue_id}/comments` with:

   ```json
   {
     "author": "Member 5",
     "body": "The failure is reproducible; the corrected approved fixture completes."
   }
   ```

7. Call `POST /api/issues/{issue_id}/explain` with no request body. Confirm the
   response says `"provider": "mock"` and explain its limitation.
8. If runtime is explicitly enabled, call
   `POST /api/debugging/analyze/runtime` using the approved error fixture
   request above. Otherwise, show that the disabled response is expected.

For a WebSocket fallback before UI integration, first create an issue in
Swagger and copy its ID. Run one command in each of two separate PowerShell
terminals; each waits for the next event:

```powershell
& $Python -c "from websockets.sync.client import connect; ws=connect('ws://127.0.0.1:8000/api/issues/ws', origin='http://127.0.0.1:5173'); print('list client connected'); print(ws.recv()); ws.close()"
```

```powershell
$IssueId = "paste-the-issue-id-here"
& $Python -c "import sys; from websockets.sync.client import connect; ws=connect('ws://127.0.0.1:8000/api/issues/'+sys.argv[1]+'/ws', origin='http://127.0.0.1:5173'); print('issue client connected'); print(ws.recv()); ws.close()" $IssueId
```

With both clients connected, patch that issue's status in Swagger. Both
clients should receive `issue.updated`. The list channel contains only
minimal issue metadata; the issue-specific channel contains the issue
response. These receive-only clients demonstrate WebSocket events, not the
React interface. For the integrated demonstration, two browser tabs are the
preferred clients.

## Troubleshooting

| Symptom | Check |
| --- | --- |
| `python.exe` not found | Confirm the repository virtual environment exists at `.venv\Scripts\python.exe`; use the project environment containing backend dependencies. |
| Frontend command fails or Vite is incompatible | Check `node --version` against the package engine; install locked frontend packages with `npm.cmd ci` from `frontend`. |
| Port 8000 is in use | Stop only the local process you started, or choose another port and update `VITE_DEBUGGING_API_BASE_URL` and the WebSocket origin configuration consistently. |
| Swagger is unavailable | Check that Uvicorn started without import errors and is listening on `127.0.0.1:8000`. |
| Runtime returns disabled (`503`) | This is expected until the backend is restarted with `HYPERFLOW_ENABLE_LOCAL_RUNTIME_ANALYSIS=true`. Keep the listener loopback-only. |
| Runtime fixture cannot be found | Confirm `HYPERFLOW_WORKSPACE_ROOT` points to the repository root and use an exact approved relative filename. |
| WebSocket connection is rejected | Confirm the browser origin exactly matches an entry in `HYPERFLOW_WS_ALLOWED_ORIGINS`; keep the two clients on the same origin. |
| Workspace is not visible | The default page is still the placeholder. Use Swagger until Leah approves and the team integrates the page. |
| AI explanation looks unrelated | It is mock-only canned example content. Do not treat it as a diagnosis or claim a live model was used. |
| Database contains old demo rows | Confirm the backend terminal is using the generated `$DemoDb` path. Each run of the setup commands creates a new database file. |

Keep the backend on one worker for the demo: WebSocket connections are held
in process memory and do not have cross-worker pub/sub or durable event
replay. The local API also lacks authentication and authorization.

## Short presentation script

> “My contribution adds the collaborative debugging backend and a frontend
> workspace that consumes real issue, analysis, discussion, and WebSocket
> APIs. Static analysis is limited to reviewed fixtures; runtime execution is
> disabled by default and only runs approved local scripts after explicit
> operator opt-in. The issue store prevents duplicate findings, tracks
> statuses, and supports shared snippets and comments. The workspace receives
> live updates and recovers state after reconnecting. The explanation panel
> currently uses a clearly labeled mock provider, not a live model. The
> workspace has been verified against a local backend, and its remaining app
> integration is gated on approval to replace the existing page placeholder.”

## Outstanding team integration requirements

- Leah's approval to replace/connect the existing
  `CollaborativeDebuggingPage.tsx` placeholder without duplicating navigation
  or changing the shared theme.
- Team review of the debugging API contracts, including the dashboard
  resolution-rate treatment of closed issues.
- Member 2's approval and implementation work before any live AI provider is
  enabled; the current endpoint is mock-only.
- Group approval before adding Jest dependencies or changing shared test
  configuration. Current feature tests use the repository's existing Node
  test setup.
- Authentication, issue-level authorization, request controls, and shared
  WebSocket pub/sub before any non-local or multi-worker deployment.

No navigation, global theme, shared dependency manifest, or shared test
configuration changes are part of this demonstration guide.
