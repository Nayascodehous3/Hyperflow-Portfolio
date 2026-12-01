# Live collaboration backend

This package owns the live-code room HTTP and WebSocket routes plus the SQLite Yjs update store. It is separate from `app.debugging`, whose WebSocket carries issue notifications rather than document edits.

- `POST /api/live-collaboration/rooms` creates an invite-link room.
- `WS /ws/live-collaboration/{room_id}` synchronizes document updates and participant awareness.
- `HYPERFLOW_LIVE_COLLAB_DB` can override the default ignored SQLite file under `backend/data/`.
- `HYPERFLOW_LIVE_COLLAB_ALLOWED_ORIGINS` is a comma-separated browser-origin allowlist.
- Each room's stored update log is limited to 32 MiB. Live fanout is process-local, so run one API worker for this demo.

There is no user authentication or room-level authorization yet. A room URL acts as a bearer invite link: anyone who has it can view and edit that room. Deploy behind a trusted access boundary until authentication is added.
