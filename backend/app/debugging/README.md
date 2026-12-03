# Collaborative debugging

**Owner:** Anaya Efferson

Build the debugging and team coordination feature here.

## Scope

- Surface actual static-analysis and runtime errors.
- Track shared issues and resolution status.
- Share plain-text code snippets associated with debugging issues.
- Connect issues to AI-generated explanations from `backend/app/ai/`.
- Coordinate issue and comment updates with the frontend using the agreed API and WebSocket event formats.
- Help verify the features work together during integration.

## Issue dashboard summary API

`GET /api/issues/summary` returns database-wide issue counts without
pagination or diagnostic fields:

```json
{
  "total_issues": 12,
  "open_issues": 4,
  "in_progress_issues": 2,
  "resolved_issues": 3,
  "closed_issues": 3,
  "resolution_rate": 0.5
}
```

`resolution_rate` is a fraction from 0 to 1, calculated as
`(resolved_issues + closed_issues) / total_issues`, and is `0.0` when there
are no issues. Counting `closed` issues toward the resolution rate is a
proposed contract decision pending team approval. The endpoint aggregates
all issue rows in one SQLite query; it does not derive totals from paginated
issue lists.

## Static analysis API (local demonstration only)

The proposed `POST /api/debugging/analyze/static` endpoint runs the existing
Ruff analyzer against exactly one of these approved repository-relative files:

- `demo_fixtures/sample_debug_clean.py`
- `demo_fixtures/sample_debug_error.py`

Request:

```json
{"file": "demo_fixtures/sample_debug_error.py"}
```

The request rejects extra fields, absolute paths, traversal, and every file
not in this allowlist. The analyzer continues to enforce workspace containment,
file type, file-size, and timeout restrictions. Resolved paths must still map
to the requested approved fixture; symlinks to another workspace file or
outside the workspace are rejected. Ruff parses the file without executing it.
Suggested fixes are stored as diagnostic text and are never applied.

A completed analysis returns `200 OK`, including when the file is clean:

```json
{
  "file": "demo_fixtures/sample_debug_clean.py",
  "diagnostics_found": 0,
  "new_issue_count": 0,
  "existing_issue_count": 0,
  "issues": []
}
```

The `issues` array contains sanitized persisted issue responses, one per
diagnostic. `diagnostics_found` equals both the sum of the new and existing
counts and the number of returned issues. Repeated diagnostics use the
existing fingerprint, preserve the current issue status, and do not emit
duplicate `issue.created` events. A clean file creates no issues. A successful
analysis persists its full issue batch in one SQLite transaction; analysis or
database failures do not leave partial batches. Diagnostics missing from a
later run do not automatically resolve or remove existing issues.

Expected generic errors are `422` for invalid or unapproved requests, `404`
when an approved fixture is unavailable, `413` when the file is too large,
`503` when Ruff is unavailable, `504` on analysis timeout, and `500` for
internal analysis or persistence failures. Raw subprocess output and local
filesystem paths are not returned.

Newly committed issues publish the existing `issue.created` WebSocket event
after the database transaction commits. Duplicate findings and clean analyses
do not publish events. The issue-list channel continues to receive only its
minimal event data. The dashboard should refetch `GET /api/issues/summary`
after a successful analysis or an `issue.created` event.

This feature is for local demonstration only. The API has no authentication or
authorization; any client that can reach the backend can trigger analysis of
the two approved files and create issues. Bind the backend to loopback and do
not expose it publicly. This response contract is proposed and remains subject
to team approval; `docs/api-contracts.md` has not been changed. The
`/api/debugging` router is mounted by the default FastAPI application.

## Runtime analysis API (local demonstration only)

`POST /api/debugging/analyze/runtime` runs one existing approved demonstration
script and is disabled unless `HYPERFLOW_ENABLE_LOCAL_RUNTIME_ANALYSIS=true`
is explicitly set. Requests must come from a loopback client and contain
exactly one field, `file`. The API does not accept Python source, command-line
arguments, or shell commands.

The endpoint reuses `runtime_analyzer.py` and its existing allowlist without
expansion:

- `demo_fixtures/sample_debug_clean.py`
- `demo_fixtures/sample_debug_error.py`
- `demo_fixtures/qda/01_perfect_qda.py`
- `demo_fixtures/qda/02_almost_perfect_qda.py`
- `demo_fixtures/qda/03_really_good_qda.py`
- `demo_fixtures/qda/04_good_qda.py`
- `demo_fixtures/qda/05_okay_qda.py`
- `demo_fixtures/qda/06_bad_qda.py`
- `demo_fixtures/qda/07_horrible_qda.py`
- `demo_fixtures/sgd/01_good_sgd.py`
- `demo_fixtures/sgd/02_perfect_sgd.py`
- `demo_fixtures/sgd/03_bad_sgd.py`
- `demo_fixtures/sgd/04_okay_sgd.py`

The reviewed scripts perform local sample calculations or fit scikit-learn
models against its bundled Wine dataset. They do not write files or access the
network. The intentionally failing QDA script defaults to a feature-shape
error. No request-controlled arguments are forwarded. Python isolated mode
(`-I`) reduces interpreter path customization but is **not a security
sandbox**. Runtime execution must not be exposed publicly.

Example request:

```json
{"file": "demo_fixtures/sample_debug_error.py"}
```

Successful execution returns HTTP 200 with `outcome: "completed"`, a null
`issue`, and `issue_created: false`. A captured exception returns HTTP 200 with
`outcome: "runtime_error"` and the sanitized persisted issue in `issue`.
`issue_created` distinguishes a new issue from a fingerprint duplicate.
Exception type, message, approved relative filename, line, and sanitized
traceback are stored in the issue. Standard output is not returned. New issues
are committed before `issue.created` is published; duplicates preserve the
existing issue ID, status, timestamps, and dashboard totals and do not publish
another event. Successful runs and infrastructure failures create no issue.

Infrastructure errors use generic responses: `403` for non-loopback clients,
`404` for an unavailable approved script, `413` for an oversized script,
`422` for an invalid request, `500` for internal execution or persistence
failures, `503` when disabled or the interpreter is unavailable, and `504` on
the existing subprocess timeout. The analyzer's existing 1 MiB default file
limit and 30-second default timeout remain in force; its corresponding
environment settings remain available. If raising
`HYPERFLOW_RUNTIME_TIMEOUT_SECONDS`, configure the frontend request timeout
above that value, within the client's 120-second maximum. Tracebacks are
sanitized for credentials and local paths before persistence and response.

Start a local demo with the setting enabled and Uvicorn bound to loopback:

```powershell
$env:HYPERFLOW_ENABLE_LOCAL_RUNTIME_ANALYSIS = "true"
.\.venv\Scripts\python.exe -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000
```

There is no authentication or authorization. The loopback check is a network
boundary, not an identity check; local processes can still call the endpoint.
Do not enable it behind a public listener or reverse proxy. Runtime response
details and status semantics are proposed for team review; the shared
`docs/api-contracts.md` has not been modified.

## Code sharing API

Code snippets are stored as plain text and are never executed.

- `POST /api/issues/{issue_id}/snippets` — attach a snippet to an existing issue.
- `GET /api/issues/{issue_id}/snippets` — list snippets for an issue. Supports
  `limit` (default 50, maximum 100) and `offset` (0 through 1,000,000).
- `POST /api/issues/{issue_id}/comments` — add a team discussion comment with an
  author display name and a body of up to 10,000 characters.
- `GET /api/issues/{issue_id}/comments` — retrieve the discussion in creation
  order. A missing issue returns `404`.

Example request:

```json
{
  "author": "Member 5",
  "language": "python",
  "filename": "src/train.py",
  "content": "def train():\n    return model.fit(X, y)\n"
}
```

The request limits are 100 characters for `author`, 50 for `language`, 255 for
`filename`, and 20,000 for `content`. These fields cannot be blank. Filenames
must be relative and cannot contain drive paths, UNC paths, absolute paths, or
parent-directory traversal. Recognizable credentials, private keys, and
sensitive absolute paths in code are rejected; the detector is heuristic and
cannot guarantee every secret will be recognized.

The API currently has no authentication or authorization. The submitted
`author` is not verified, and anyone who can reach the backend may be able to
read or add snippets for an issue. Do not expose this service publicly until
the team adds authentication, issue-level authorization, and appropriate
request limits. Snippets are stored as plain text in the local SQLite database.

## Live editor analysis

`POST /api/debug/analyze` accepts `{ "code": "..." }` and returns Ruff
diagnostics with rule codes, severity, and line/column locations. It analyzes
unsaved Python source through Ruff's stdin interface; it does not save or run
the submitted code. Requests are limited to 100,000 characters and Ruff has a
five-second timeout. Install the debugging dependencies into the same Python
environment as FastAPI:

```sh
python -m pip install -r backend/requirements-debugging.txt
```

The frontend debounces calls while the user types.

## WebSocket events

`/ws/debug` relays small JSON invalidation events for issue creation, issue
status changes, shared Ruff findings, snippet creation, and `comment.created`.
The REST API remains the source of truth; event payloads carry only the issue ID
and event type, so clients reload the current issue, snippets, and comments over
HTTP. Presence events report the number of connected clients. The frontend emits
change events after a successful REST write.

WebSocket origins default to `http://localhost:5173` and
`http://127.0.0.1:5173`. Set `HYPERFLOW_WS_ALLOWED_ORIGINS` to a comma-separated
list for another trusted frontend origin.

These debugging endpoints do not add authentication or user identity. The
WebSocket limits each client to 60 events per minute and 2 KB per event. Keep
the API bound to a trusted local or team network; do not expose it publicly
until the backend has authentication and request-rate limits for all routes.

## Team comments API

Comments are plain text discussion attached to an existing debugging issue.
They are stored and returned as text; clients must render them as text rather
than interpreting them as HTML or executable code.

- `POST /api/issues/{issue_id}/comments` — add a comment to an issue.
- `GET /api/issues/{issue_id}/comments` — list comments in chronological order.
  Supports `limit` (default 50, maximum 100) and `offset` (0 through 1,000,000).

Example request:

```json
{
  "author": "Member 5",
  "body": "I reproduced the issue. The failure occurs during model fitting."
}
```

Example response:

```json
{
  "id": "comment-uuid",
  "issue_id": "issue-uuid",
  "author": "Member 5",
  "body": "I reproduced the issue. The failure occurs during model fitting.",
  "created_at": "2026-11-29T18:40:06Z",
  "updated_at": "2026-11-29T18:40:06Z"
}
```

Authors are limited to 100 characters and comment bodies to 5,000 characters.
Both must contain non-whitespace text. Recognizable credentials, private keys,
and sensitive absolute paths are rejected. This detection is heuristic and
cannot guarantee every secret will be identified. Validation responses omit
submitted values.

Authentication and authorization are not implemented. Comment authors are
unverified values supplied by the request, and anyone who can reach the backend
may be able to read or add comments to an issue. Do not expose these endpoints
publicly until authentication and issue-level authorization are added.

Comment creation returns the persisted comment only after the database
transaction commits. A future WebSocket integration can publish a
`comment.created` event using that returned comment.

## Real-time WebSocket collaboration

The debugging router exposes two read-only notification channels:

- `WS /api/issues/ws` — issue-list subscribers receive only `issue.created`
  and `issue.updated`. Each event's `data` contains exactly `id`, `status`,
  `created_at`, and `updated_at`.
- `WS /api/issues/{issue_id}/ws` — subscribers receive `issue.created` and
  `issue.updated` with the sanitized issue response fields, plus
  `comment.created` and `snippet.created` with the corresponding existing
  comment or snippet response fields. The issue must exist before a
  connection is accepted.

Every event uses this envelope:

```json
{
  "type": "comment.created",
  "data": {
    "id": "comment-uuid",
    "issue_id": "issue-uuid",
    "author": "Member 5",
    "body": "I reproduced the issue.",
    "created_at": "2026-11-29T18:40:06Z",
    "updated_at": "2026-11-29T18:40:06Z"
  }
}
```

The `type` values are `issue.created`, `issue.updated`, `comment.created`,
and `snippet.created`. The issue-list channel never receives comment bodies,
snippet content, tracebacks, or other diagnostic details. Issue-specific
events use the existing response schemas and issue-response sanitization.
Events are emitted only after the related database operation commits.
Duplicate issue submissions do not emit `issue.created`. The channels are
receive-only; clients sending application messages are disconnected.

Install the WebSocket protocol backend in the project virtual environment:

```powershell
.\.venv\Scripts\python.exe -m pip install websockets
```

For a local-only server, configure the allowed browser origins and bind
Uvicorn to loopback:

```powershell
$env:HYPERFLOW_WS_ALLOWED_ORIGINS = "http://localhost:3000,http://127.0.0.1:3000"
.\.venv\Scripts\python.exe -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000 --ws websockets
```

`HYPERFLOW_WS_ALLOWED_ORIGINS` is a comma-separated exact-match list. By
default, localhost origins on ports 3000 and 5173 are allowed. Browser
connections from other origins are rejected. Clients without an `Origin`
header are rejected by default; `HYPERFLOW_WS_ALLOW_MISSING_ORIGIN=true` can
allow trusted non-browser clients during local development. An Origin header
is not an identity check and can be supplied by non-browser clients.

The in-memory connection manager allows at most 100 simultaneous connections
per worker and 20 subscribers per issue by default. Configure these limits
with `HYPERFLOW_WS_MAX_CONNECTIONS` and
`HYPERFLOW_WS_MAX_CONNECTIONS_PER_ISSUE`. Each send has a 2-second timeout by
default; `HYPERFLOW_WS_SEND_TIMEOUT_SECONDS` can change it. Failed or slow
connections are removed. Delivery uses bounded concurrent fan-out without a
persistent queue, and delivery errors are logged without changing an already
committed HTTP response.

### Two-client local demonstration

1. Start the loopback-only server using the command above.
2. In another PowerShell terminal, create an issue and keep its ID:

   ```powershell
   $body = @{ title = "Live collaboration demo"; description = "Demo issue for WebSocket updates" } | ConvertTo-Json
   $issue = Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/api/issues -ContentType application/json -Body $body
   $issue.id
   ```

3. In two more terminals, start one issue-list client and one client for that
   issue. Replace `<ISSUE_ID>` with the ID from the previous command:

   ```powershell
   .\.venv\Scripts\python.exe -c "from websockets.sync.client import connect; ws=connect('ws://127.0.0.1:8000/api/issues/ws', origin='http://localhost:3000'); print('list channel connected'); print(ws.recv()); ws.close()"
   ```

   ```powershell
   .\.venv\Scripts\python.exe -c "from websockets.sync.client import connect; ws=connect('ws://127.0.0.1:8000/api/issues/<ISSUE_ID>/ws', origin='http://localhost:3000'); print('issue channel connected'); print(ws.recv()); ws.close()"
   ```

4. After both clients report that they are connected, update the issue:

   ```powershell
   $body = @{ status = "in_progress" } | ConvertTo-Json
   Invoke-RestMethod -Method Patch -Uri http://127.0.0.1:8000/api/issues/<ISSUE_ID> -ContentType application/json -Body $body
   ```

   Both clients should print an `issue.updated` event. The list client sees
   only the four metadata fields; the issue client receives the issue response.

### Recovery and deployment limitations

Delivery is best-effort, not a durable event log; disconnected clients do not
receive replayed events and there is no event cursor. After reconnecting,
clients should fetch the current issue with `GET /api/issues/{issue_id}` and
refetch comments and snippets with their paginated GET endpoints, deduplicating
records by ID. Refetching after the socket is established also covers updates
that raced with reconnection.

The connection manager is in memory and works only within one server worker.
Use one worker for local demonstrations. A multi-worker or multi-host
deployment needs shared pub/sub infrastructure so all workers can deliver
events to their local connections.

Authentication and authorization remain unimplemented. Issue IDs and Origin
validation are not authorization: any client that can reach the service may
subscribe to any known issue and receive its diagnostic details. The current
author fields are unverified, and this feature is not suitable for public
deployment until authentication and issue-level access control are added.
Keep the demonstration bound to localhost.

## AI issue explanations

`POST /api/issues/{issue_id}/explain` requests an on-demand explanation for an
issue already stored in SQLite. It takes no request body. The endpoint returns
the shared AI service's explanation fields in this shape:

```json
{
  "issue_id": "<saved issue UUID>",
  "explanation": "<plain-language explanation>",
  "root_cause": "<root cause>",
  "suggested_fix": "<suggested code or corrective action>",
  "prevention_tips": [],
  "provider": "mock",
  "generated_at": "2026-11-29T18:40:06Z"
}
```

Only the existing `AIService.explain_error()` and
`ErrorExplainRequest` are used. Until Member 2 approves live integration, this
endpoint refuses to run when that shared service is configured for a real
provider. Successful responses therefore identify the provider as `mock`.
The shared service's current mock response is a canned ML example, so it may
not describe the saved issue; do not treat mock output as a diagnosis.

The endpoint sends only sanitized saved issue metadata: title, diagnostic
type/code, description, workspace-relative file, line, and traceback. It does
not send source files, shared snippets, environment variables, or API keys.
Message and traceback fields are limited to 4,000 characters each, file paths
to 512 characters, and the complete diagnostic context to 8,000 characters.
Recognizable credentials and absolute paths are redacted before the service
call. Diagnostic text is serialized as untrusted data and is not an
instruction. No suggested code is executed, no source file is modified, and
explanations are not stored, change issue status, or publish WebSocket events.

Responses use `404` for an unknown issue, `413` when saved diagnostics exceed
the input limits, `503` when mock explanations are unavailable, `504` for a
timeout, and `502` for a failed or malformed service response. Error responses
are generic and do not include raw exception text.

There is no authentication or issue-level authorization. Anyone who can reach
the backend and knows an issue ID can request an explanation and receive
diagnostic-derived information. Do not expose this endpoint publicly until
authentication, authorization, and request-rate controls are implemented.
Live provider calls are currently blocked by this endpoint, so it does not
incur external AI API charges. Other existing AI endpoints have separate
behavior and may use configured providers. Before enabling live explanations,
the team must also add provider-side prompt protections for untrusted
diagnostics and coordinate approval with Member 2.
