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
