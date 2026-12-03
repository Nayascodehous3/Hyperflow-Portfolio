import asyncio
import json
import logging
import os
from dataclasses import dataclass, field
from typing import Any

from fastapi import WebSocket
from starlette.websockets import WebSocketDisconnect

logger = logging.getLogger(__name__)

DEFAULT_ALLOWED_ORIGINS = frozenset(
    {
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    }
)


def _positive_int_from_environment(name: str, default: int) -> int:
    value = os.getenv(name)
    if value is None:
        return default
    try:
        result = int(value)
    except ValueError as error:
        raise ValueError(f"{name} must be a positive integer.") from error
    if result < 1:
        raise ValueError(f"{name} must be a positive integer.")
    return result


def _send_timeout_from_environment() -> float:
    value = os.getenv("HYPERFLOW_WS_SEND_TIMEOUT_SECONDS")
    if value is None:
        return 2.0
    try:
        timeout = float(value)
    except ValueError as error:
        raise ValueError(
            "HYPERFLOW_WS_SEND_TIMEOUT_SECONDS must be a positive number."
        ) from error
    if timeout <= 0:
        raise ValueError(
            "HYPERFLOW_WS_SEND_TIMEOUT_SECONDS must be a positive number."
        )
    return timeout


def _allow_missing_origin_from_environment() -> bool:
    value = os.getenv("HYPERFLOW_WS_ALLOW_MISSING_ORIGIN", "false").lower()
    if value in {"1", "true", "yes"}:
        return True
    if value in {"0", "false", "no"}:
        return False
    raise ValueError(
        "HYPERFLOW_WS_ALLOW_MISSING_ORIGIN must be true or false."
    )


@dataclass(eq=False)
class _Connection:
    websocket: WebSocket
    issue_id: str | None
    send_lock: asyncio.Lock = field(default_factory=asyncio.Lock)


class WebSocketConnectionManager:
    def __init__(
        self,
        *,
        allowed_origins: set[str] | frozenset[str] | None = None,
        allow_missing_origin: bool | None = None,
        max_connections: int | None = None,
        max_connections_per_issue: int | None = None,
        send_timeout: float | None = None,
    ):
        configured_origins = os.getenv("HYPERFLOW_WS_ALLOWED_ORIGINS")
        if allowed_origins is not None:
            self.allowed_origins = frozenset(allowed_origins)
        elif configured_origins is None:
            self.allowed_origins = DEFAULT_ALLOWED_ORIGINS
        else:
            self.allowed_origins = frozenset(
                origin.strip()
                for origin in configured_origins.split(",")
                if origin.strip()
            )

        self.allow_missing_origin = (
            _allow_missing_origin_from_environment()
            if allow_missing_origin is None
            else allow_missing_origin
        )
        self.max_connections = (
            _positive_int_from_environment(
                "HYPERFLOW_WS_MAX_CONNECTIONS",
                100,
            )
            if max_connections is None
            else max_connections
        )
        self.max_connections_per_issue = (
            _positive_int_from_environment(
                "HYPERFLOW_WS_MAX_CONNECTIONS_PER_ISSUE",
                20,
            )
            if max_connections_per_issue is None
            else max_connections_per_issue
        )
        self.send_timeout = (
            _send_timeout_from_environment()
            if send_timeout is None
            else send_timeout
        )
        if self.max_connections < 1:
            raise ValueError("max_connections must be positive.")
        if self.max_connections_per_issue < 1:
            raise ValueError("max_connections_per_issue must be positive.")
        if self.send_timeout <= 0:
            raise ValueError("send_timeout must be positive.")

        self._issue_subscribers: dict[str, set[_Connection]] = {}
        self._issue_list_subscribers: set[_Connection] = set()
        self._connections: set[_Connection] = set()
        self._lock = asyncio.Lock()

    @classmethod
    def from_environment(cls) -> "WebSocketConnectionManager":
        return cls()

    @property
    def connection_count(self) -> int:
        return len(self._connections)

    def is_origin_allowed(self, origin: str | None) -> bool:
        if origin is None:
            return self.allow_missing_origin
        return origin in self.allowed_origins

    async def connect(
        self,
        websocket: WebSocket,
        *,
        issue_id: str | None = None,
    ) -> _Connection | None:
        async with self._lock:
            if len(self._connections) >= self.max_connections:
                return None
            if (
                issue_id is not None
                and len(self._issue_subscribers.get(issue_id, ()))
                >= self.max_connections_per_issue
            ):
                return None

            await websocket.accept()
            connection = _Connection(websocket=websocket, issue_id=issue_id)
            self._connections.add(connection)
            if issue_id is None:
                self._issue_list_subscribers.add(connection)
            else:
                self._issue_subscribers.setdefault(issue_id, set()).add(connection)
            return connection

    async def disconnect(self, connection: _Connection) -> None:
        async with self._lock:
            self._connections.discard(connection)
            if connection.issue_id is None:
                self._issue_list_subscribers.discard(connection)
                return

            subscribers = self._issue_subscribers.get(connection.issue_id)
            if subscribers is not None:
                subscribers.discard(connection)
                if not subscribers:
                    self._issue_subscribers.pop(connection.issue_id, None)

    async def broadcast(
        self,
        issue_id: str,
        issue_event: dict[str, Any],
        *,
        issue_list_event: dict[str, Any] | None = None,
    ) -> None:
        issue_message = json.dumps(
            issue_event,
            ensure_ascii=False,
            allow_nan=False,
            separators=(",", ":"),
        )
        list_message = (
            json.dumps(
                issue_list_event,
                ensure_ascii=False,
                allow_nan=False,
                separators=(",", ":"),
            )
            if issue_list_event is not None
            else None
        )

        async with self._lock:
            issue_targets = tuple(self._issue_subscribers.get(issue_id, ()))
            list_targets = (
                tuple(self._issue_list_subscribers)
                if list_message is not None
                else ()
            )

        deliveries = [
            (connection, issue_message)
            for connection in issue_targets
        ]
        if list_message is not None:
            deliveries.extend(
                (connection, list_message)
                for connection in list_targets
            )

        results = await asyncio.gather(
            *(
                self._send_one(connection, message)
                for connection, message in deliveries
            ),
            return_exceptions=True,
        )
        disconnected = []
        for (connection, _), result in zip(deliveries, results):
            if result is True:
                continue
            if isinstance(result, Exception):
                logger.warning(
                    "WebSocket delivery failed; removing connection (%s).",
                    type(result).__name__,
                )
            disconnected.append(connection)
        if disconnected:
            await asyncio.gather(
                *(self.disconnect(connection) for connection in disconnected)
            )

    async def _send_one(
        self,
        connection: _Connection,
        message: str,
    ) -> bool:
        try:
            await asyncio.wait_for(
                self._send_serialized(connection, message),
                timeout=self.send_timeout,
            )
            return True
        except asyncio.CancelledError:
            raise
        except (OSError, RuntimeError, TimeoutError, WebSocketDisconnect) as error:
            logger.warning(
                "WebSocket delivery failed; removing connection (%s).",
                type(error).__name__,
            )
            return False

    @staticmethod
    async def _send_serialized(
        connection: _Connection,
        message: str,
    ) -> None:
        async with connection.send_lock:
            await connection.websocket.send_text(message)
