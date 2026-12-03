"""HTTP and WebSocket APIs for shareable collaborative code rooms."""

import asyncio
import base64
import binascii
import json
import os
import re
import time
from dataclasses import dataclass, field

from fastapi import APIRouter, HTTPException, WebSocket, WebSocketDisconnect
from app.demo_auth import websocket_session_is_valid

from .store import LiveRoomStore, RoomLimitError, RoomNotFoundError

http_router = APIRouter(prefix="/api/live-collaboration", tags=["Live Coding"])
websocket_router = APIRouter(prefix="/ws/live-collaboration", tags=["Live Coding"])

ROOM_ID_PATTERN = re.compile(r"^[A-Za-z0-9_-]{16,64}$")
MAX_MESSAGE_BYTES = 384 * 1024
MAX_UPDATE_BYTES = 256 * 1024
MAX_EVENTS_PER_MINUTE = 1_800
LOCAL_ORIGINS = {
    f"http://{host}:{port}"
    for host in ("localhost", "127.0.0.1")
    for port in (5173, 5177, 5178, 5182)
}
store = LiveRoomStore()


@dataclass
class LiveRoom:
    clients: set[WebSocket] = field(default_factory=set)
    awareness: dict[WebSocket, str] = field(default_factory=dict)
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)


rooms: dict[str, LiveRoom] = {}
rooms_lock = asyncio.Lock()


async def _get_room(room_id: str) -> LiveRoom:
    async with rooms_lock:
        return rooms.setdefault(room_id, LiveRoom())


def _allowed_origins() -> set[str]:
    configured = os.getenv("HYPERFLOW_LIVE_COLLAB_ALLOWED_ORIGINS", "")
    if not configured.strip():
        return LOCAL_ORIGINS
    return {origin.strip().rstrip("/") for origin in configured.split(",") if origin.strip()}


def _decode_update(value: object, maximum: int) -> bytes | None:
    if not isinstance(value, str) or len(value) > maximum * 2:
        return None
    try:
        decoded = base64.b64decode(value, validate=True)
    except (ValueError, binascii.Error):
        return None
    return decoded if 0 < len(decoded) <= maximum else None


async def _broadcast(room: LiveRoom, message: dict, exclude: WebSocket | None = None) -> None:
    async with room.lock:
        stale: list[WebSocket] = []
        for client in tuple(room.clients):
            if client is exclude:
                continue
            try:
                await client.send_json(message)
            except Exception:
                stale.append(client)
        for client in stale:
            room.clients.discard(client)
            room.awareness.pop(client, None)


def create_room_response() -> dict[str, str]:
    return {"room_id": store.create_room()}


@http_router.post("/rooms", status_code=201)
def create_room():
    return create_room_response()


@websocket_router.websocket("/{room_id}")
async def collaborative_room(websocket: WebSocket, room_id: str) -> None:
    if not websocket_session_is_valid(websocket):
        await websocket.close(code=1008, reason="Demo sign-in required")
        return
    origin = websocket.headers.get("origin", "").rstrip("/")
    if origin not in _allowed_origins() or not ROOM_ID_PATTERN.fullmatch(room_id):
        await websocket.close(code=1008)
        return

    if not await asyncio.to_thread(store.room_exists, room_id):
        await websocket.close(code=1008, reason="Live coding room not found")
        return

    room = await _get_room(room_id)
    protocols = websocket.scope.get("subprotocols", [])
    await websocket.accept(subprotocol="hyperflow-demo" if "hyperflow-demo" in protocols else None)
    try:
        async with room.lock:
            updates = await asyncio.to_thread(store.get_updates, room_id)
            room.clients.add(websocket)
            awareness_updates = list(room.awareness.values())
            connected_count = len(room.clients)

        await websocket.send_json({"type": "room.joined", "connected_count": connected_count})
        for update in updates:
            await websocket.send_json({
                "type": "doc.update",
                "update": base64.b64encode(update).decode("ascii"),
            })
        for update in awareness_updates:
            await websocket.send_json({"type": "awareness.update", "update": update})
        await websocket.send_json({"type": "room.ready", "connected_count": connected_count})
        await _broadcast(room, {"type": "presence.changed", "connected_count": connected_count})

        minute_started = time.monotonic()
        event_count = 0
        while True:
            raw_message = await websocket.receive_text()
            if len(raw_message.encode("utf-8")) > MAX_MESSAGE_BYTES:
                await websocket.close(code=1009, reason="Live editor message is too large")
                return

            now = time.monotonic()
            if now - minute_started >= 60:
                minute_started = now
                event_count = 0
            event_count += 1
            if event_count > MAX_EVENTS_PER_MINUTE:
                await websocket.close(code=1008, reason="Too many live editor updates")
                return

            try:
                message = json.loads(raw_message)
            except ValueError:
                await websocket.send_json({"type": "error", "message": "Expected a JSON message."})
                continue

            message_type = message.get("type") if isinstance(message, dict) else None
            if message_type == "doc.update":
                update = _decode_update(message.get("update"), MAX_UPDATE_BYTES)
                if update is None:
                    await websocket.send_json({"type": "error", "message": "Invalid document update."})
                    continue
                try:
                    await asyncio.to_thread(store.add_update, room_id, update)
                except RoomLimitError:
                    await websocket.send_json({
                        "type": "error",
                        "message": "This room has reached its stored update limit. Create a new room to continue.",
                    })
                    continue
                except RoomNotFoundError:
                    await websocket.close(code=1008, reason="Live coding room not found")
                    return
                await _broadcast(room, {"type": "doc.update", "update": message["update"]}, exclude=websocket)
            elif message_type == "awareness.update":
                update = _decode_update(message.get("update"), 16 * 1024)
                if update is None:
                    await websocket.send_json({"type": "error", "message": "Invalid cursor/presence update."})
                    continue
                encoded_update = message["update"]
                async with room.lock:
                    room.awareness[websocket] = encoded_update
                await _broadcast(room, {"type": "awareness.update", "update": encoded_update}, exclude=websocket)
            else:
                await websocket.send_json({"type": "error", "message": "Unsupported live editor message."})
    except WebSocketDisconnect:
        pass
    finally:
        async with room.lock:
            room.clients.discard(websocket)
            room.awareness.pop(websocket, None)
            connected_count = len(room.clients)
        await _broadcast(room, {"type": "presence.changed", "connected_count": connected_count})
