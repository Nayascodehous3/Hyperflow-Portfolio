# Live coding feature

This feature is isolated from the code assistant and team debugging pages. It provides a shared Python editor using Yjs, CodeMirror, and a separate FastAPI WebSocket route.

## How it works

- Create a room or join with a room ID / invite URL.
- The Yjs document synchronizes edits and CodeMirror awareness shares participant names, cursor positions, and selections.
- Python syntax feedback is calculated in each browser with the local Python parser. Code is not executed by this editor.
- AI suggestions and traceback explanations reuse the existing assistant endpoints only when a user clicks an action. Applying a suggestion replaces the shared document for everyone.
- The backend stores the Yjs update log in SQLite at `backend/data/live-collaboration.sqlite3` by default. Set `HYPERFLOW_LIVE_COLLAB_DB` to choose another path.
- The current backend broadcasts within a single process. Run one backend worker for this demo; multi-worker hosting needs a shared WebSocket pub/sub coordinator.

## Access and deployment

Room IDs are unguessable invite links, but there is no sign-in or per-room authorization yet. Anyone with a room link can read and edit. Use a trusted backend and share links only with teammates. Configure browser origins with `HYPERFLOW_LIVE_COLLAB_ALLOWED_ORIGINS` as a comma-separated list. The default allows `http://localhost:5173` and `http://127.0.0.1:5173`.

The backend creates rooms using `POST /api/live-collaboration/rooms`, and accepts room WebSockets at `/ws/live-collaboration/{room_id}`. The frontend can point at a different backend using `VITE_API_BASE_URL`.
