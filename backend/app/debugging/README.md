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
