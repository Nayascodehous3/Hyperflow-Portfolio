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
