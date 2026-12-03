"""Small WebSocket event hub for collaborative debugging invalidations."""

import asyncio
import json
import os
import re
import time
from datetime import datetime, timezone

from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from app.demo_auth import websocket_session_is_valid

router = APIRouter(prefix="/ws", tags=["Collaborative Debugging"])
MAX_EVENT_BYTES = 2_048
MAX_EVENTS_PER_MINUTE = 60
ISSUE_ID_PATTERN = re.compile(r"^[A-Za-z0-9_.:-]{1,128}$")
ALLOWED_EVENTS = {
    "issue.created",
    "issue.status_changed",
    "issue.diagnostic_shared",
    "snippet.created",
    "comment.created",
}
LOCAL_ORIGINS = {
    f"http://{host}:{port}"
    for host in ("localhost", "127.0.0.1")
    for port in (5173, 5177, 5178, 5182)
}


class DebugEventHub:
    def __init__(self) -> None:
        self.clients: set[WebSocket] = set()
        self.lock = asyncio.Lock()

    async def connect(self, websocket: WebSocket) -> None:
        protocols = websocket.scope.get("subprotocols", [])
        await websocket.accept(subprotocol="hyperflow-demo" if "hyperflow-demo" in protocols else None)
        self.clients.add(websocket)
        await self.broadcast_presence()

    async def disconnect(self, websocket: WebSocket) -> None:
        self.clients.discard(websocket)
        await self.broadcast_presence()

    async def broadcast_presence(self) -> None:
        await self.broadcast({"type": "presence.changed", "connected_count": len(self.clients)})

    async def broadcast(self, message: dict) -> None:
        async with self.lock:
            stale: list[WebSocket] = []
            for client in tuple(self.clients):
                try:
                    await client.send_json(message)
                except Exception:
                    stale.append(client)
            for client in stale:
                self.clients.discard(client)


hub = DebugEventHub()


def _allowed_origins() -> set[str]:
    configured = os.getenv("HYPERFLOW_WS_ALLOWED_ORIGINS", "")
    if not configured.strip():
        return LOCAL_ORIGINS
    return {origin.strip().rstrip("/") for origin in configured.split(",") if origin.strip()}


@router.websocket("/debug")
async def debug_events(websocket: WebSocket) -> None:
    if not websocket_session_is_valid(websocket):
        await websocket.close(code=1008, reason="Demo sign-in required")
        return
    origin = websocket.headers.get("origin", "").rstrip("/")
    if origin not in _allowed_origins():
        await websocket.close(code=1008)
        return

    await hub.connect(websocket)
    minute_started = time.monotonic()
    event_count = 0
    try:
        while True:
            raw_message = await websocket.receive_text()
            if len(raw_message.encode("utf-8")) > MAX_EVENT_BYTES:
                await websocket.close(code=1009, reason="Event payload is too large")
                return

            now = time.monotonic()
            if now - minute_started >= 60:
                minute_started = now
                event_count = 0
            event_count += 1
            if event_count > MAX_EVENTS_PER_MINUTE:
                await websocket.close(code=1008, reason="Too many events")
                return

            try:
                request = json.loads(raw_message)
            except json.JSONDecodeError:
                await websocket.send_json({"type": "error", "message": "Expected a JSON event."})
                continue

            event_type = request.get("type") if isinstance(request, dict) else None
            issue_id = request.get("issue_id") if isinstance(request, dict) else None
            if event_type not in ALLOWED_EVENTS or not isinstance(issue_id, str) or not ISSUE_ID_PATTERN.fullmatch(issue_id):
                await websocket.send_json({"type": "error", "message": "Unsupported debugging event."})
                continue

            await hub.broadcast(
                {
                    "type": event_type,
                    "issue_id": issue_id,
                    "occurred_at": datetime.now(timezone.utc).isoformat(),
                }
            )
    except WebSocketDisconnect:
        pass
    finally:
        await hub.disconnect(websocket)
