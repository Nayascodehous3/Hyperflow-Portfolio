"""Shared-password access gate for public classroom/demo deployments."""

from __future__ import annotations

import os
import secrets
import threading
import time
from collections import defaultdict

from fastapi import APIRouter, HTTPException, Request, WebSocket
from pydantic import BaseModel, Field
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse

router = APIRouter(prefix="/auth", tags=["Demo access"])
SESSION_TTL_SECONDS = 12 * 60 * 60
FAILED_ATTEMPT_WINDOW_SECONDS = 15 * 60
MAX_FAILED_ATTEMPTS = 8
_lock = threading.Lock()
_sessions: dict[str, float] = {}
_failed_attempts: dict[str, list[float]] = defaultdict(list)


def auth_required() -> bool:
    return os.getenv("HYPERFLOW_REQUIRE_DEMO_AUTH", "0").strip() == "1"


def validate_auth_configuration() -> None:
    if auth_required() and not os.getenv("HYPERFLOW_DEMO_PASSWORD", ""):
        raise RuntimeError("HYPERFLOW_DEMO_PASSWORD is required when demo authentication is enabled.")


def session_is_valid(token: str | None) -> bool:
    if not auth_required():
        return True
    if not token:
        return False
    now = time.time()
    with _lock:
        expired = [key for key, expires_at in _sessions.items() if expires_at <= now]
        for key in expired:
            _sessions.pop(key, None)
        return _sessions.get(token, 0) > now


def _token_from_authorization(value: str | None) -> str | None:
    if not value:
        return None
    scheme, separator, token = value.partition(" ")
    return token.strip() if separator and scheme.lower() == "bearer" and token.strip() else None


def websocket_session_is_valid(websocket: WebSocket) -> bool:
    if not auth_required():
        return True
    protocols = websocket.scope.get("subprotocols", [])
    token = next((value.removeprefix("bearer.") for value in protocols if value.startswith("bearer.")), None)
    return session_is_valid(token)


class DemoAccessMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        if (
            not auth_required()
            or request.url.path in {"/", "/auth/config", "/auth/login"}
            or request.method == "OPTIONS"
        ):
            return await call_next(request)

        token = _token_from_authorization(request.headers.get("authorization"))
        if not session_is_valid(token):
            return JSONResponse({"detail": "Sign in to the HyperFlow demo to continue."}, status_code=401)
        return await call_next(request)


class LoginRequest(BaseModel):
    password: str = Field(min_length=1, max_length=512)


@router.get("/config")
def auth_config():
    return {"required": auth_required()}


@router.post("/login")
def login(body: LoginRequest, request: Request):
    if not auth_required():
        return {"required": False}

    password = os.getenv("HYPERFLOW_DEMO_PASSWORD", "")
    client = request.client.host if request.client else "unknown"
    now = time.time()
    with _lock:
        recent = [stamp for stamp in _failed_attempts[client] if now - stamp < FAILED_ATTEMPT_WINDOW_SECONDS]
        _failed_attempts[client] = recent
        if len(recent) >= MAX_FAILED_ATTEMPTS:
            raise HTTPException(status_code=429, detail="Too many attempts. Wait 15 minutes and try again.")
        if not secrets.compare_digest(body.password, password):
            recent.append(now)
            raise HTTPException(status_code=401, detail="That demo password did not match.")
        _failed_attempts.pop(client, None)
        token = secrets.token_urlsafe(32)
        _sessions[token] = now + SESSION_TTL_SECONDS

    return {"token": token, "expires_in": SESSION_TTL_SECONDS}
