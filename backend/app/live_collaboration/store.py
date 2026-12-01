"""Small SQLite update log for shared Yjs editor rooms."""

import os
import secrets
import sqlite3
from pathlib import Path

MAX_ROOM_BYTES = 32 * 1024 * 1024


class RoomNotFoundError(Exception):
    pass


class RoomLimitError(Exception):
    pass


class LiveRoomStore:
    def __init__(self) -> None:
        configured_path = os.getenv("HYPERFLOW_LIVE_COLLAB_DB")
        if configured_path:
            self.path = Path(configured_path).expanduser().resolve()
        else:
            self.path = Path(__file__).resolve().parents[2] / "data" / "live-collaboration.sqlite3"

    def _connect(self) -> sqlite3.Connection:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        connection = sqlite3.connect(self.path, timeout=5)
        connection.execute("PRAGMA busy_timeout = 5000")
        connection.execute("PRAGMA foreign_keys = ON")
        connection.executescript(
            """
            CREATE TABLE IF NOT EXISTS live_rooms (
                room_id TEXT PRIMARY KEY,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );
            CREATE TABLE IF NOT EXISTS live_room_updates (
                sequence INTEGER PRIMARY KEY AUTOINCREMENT,
                room_id TEXT NOT NULL REFERENCES live_rooms(room_id) ON DELETE CASCADE,
                update_data BLOB NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );
            CREATE INDEX IF NOT EXISTS idx_live_room_updates_room
                ON live_room_updates(room_id, sequence);
            """
        )
        try:
            os.chmod(self.path.parent, 0o700)
            os.chmod(self.path, 0o600)
        except OSError:
            pass
        return connection

    def create_room(self) -> str:
        room_id = secrets.token_urlsafe(18)
        with self._connect() as connection:
            connection.execute("INSERT INTO live_rooms (room_id) VALUES (?)", (room_id,))
        return room_id

    def room_exists(self, room_id: str) -> bool:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT 1 FROM live_rooms WHERE room_id = ?",
                (room_id,),
            ).fetchone()
        return row is not None

    def get_updates(self, room_id: str) -> list[bytes]:
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT update_data FROM live_room_updates "
                "WHERE room_id = ? ORDER BY sequence",
                (room_id,),
            ).fetchall()
        return [bytes(row[0]) for row in rows]

    def add_update(self, room_id: str, update_data: bytes) -> None:
        with self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            room = connection.execute(
                "SELECT 1 FROM live_rooms WHERE room_id = ?",
                (room_id,),
            ).fetchone()
            if room is None:
                raise RoomNotFoundError
            size = connection.execute(
                "SELECT COALESCE(SUM(length(update_data)), 0) "
                "FROM live_room_updates WHERE room_id = ?",
                (room_id,),
            ).fetchone()[0]
            if size + len(update_data) > MAX_ROOM_BYTES:
                raise RoomLimitError
            connection.execute(
                "INSERT INTO live_room_updates (room_id, update_data) VALUES (?, ?)",
                (room_id, sqlite3.Binary(update_data)),
            )
