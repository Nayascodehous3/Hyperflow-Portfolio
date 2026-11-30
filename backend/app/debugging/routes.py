import asyncio
import logging
import re
import sqlite3
import threading
from typing import Annotated

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    HTTPException,
    Query,
    Request,
    WebSocket,
    WebSocketDisconnect,
    status,
)
from fastapi.exceptions import RequestValidationError
from fastapi.routing import APIRoute
from pydantic import ValidationError
from starlette.concurrency import run_in_threadpool

from .ai_explanation import (
    AIExplanationError,
    AIExplanationInputTooLarge,
    AIExplanationInvalidResponse,
    AIExplanationRateLimited,
    AIExplanationTimeout,
    AIExplanationUnavailable,
    AIServiceProtocol,
    create_issue_explanation,
    get_ai_service,
)
from .code_snippet_store import CodeSnippetStore
from .issue_store import IssueStore
from .schemas import (
    CodeSnippetCreateRequest,
    CodeSnippetListResponse,
    CodeSnippetResponse,
    CommentCreateRequest,
    CommentListResponse,
    CommentResponse,
    IssueCreateRequest,
    IssueExplanationResponse,
    IssueListResponse,
    IssueResponse,
    IssueStatus,
    IssueSummaryResponse,
    IssueUpdateRequest,
)
from .websocket_manager import WebSocketConnectionManager

logger = logging.getLogger(__name__)
_manager_creation_lock = threading.Lock()


class SanitizedValidationRoute(APIRoute):
    def get_route_handler(self):
        original_handler = super().get_route_handler()

        async def route_handler(request: Request):
            try:
                return await original_handler(request)
            except RequestValidationError as error:
                safe_errors = [
                    {
                        "loc": item.get("loc", ()),
                        "msg": item.get("msg", "Invalid request."),
                        "type": item.get("type", "value_error"),
                    }
                    for item in error.errors()
                ]
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                    detail=safe_errors,
                ) from None

        return route_handler


router = APIRouter(
    prefix="/api/issues",
    tags=["Collaborative Debugging"],
    route_class=SanitizedValidationRoute,
)

MAX_LIST_LIMIT = 100
MAX_SNIPPET_LIST_LIMIT = 100
MAX_SNIPPET_OFFSET = 1_000_000
MAX_COMMENT_LIST_LIMIT = 100
MAX_COMMENT_OFFSET = 1_000_000
AI_EXPLANATION_TIMEOUT_SECONDS = 15


def get_issue_store(request: Request) -> IssueStore:
    override = getattr(request.app.state, "issue_store_override", None)
    if override is not None:
        return override
    return IssueStore()


def get_code_snippet_store(request: Request) -> CodeSnippetStore:
    override = getattr(request.app.state, "code_snippet_store_override", None)
    if override is not None:
        return override
    return CodeSnippetStore()


def _sanitize_diagnostic_text(
    value: str | None,
    *,
    redact_paths: bool = True,
) -> str | None:
    if value is None:
        return None
    private_key_pattern = re.compile(
        r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----.*?"
        r"-----END [A-Z0-9 ]*PRIVATE KEY-----",
        re.IGNORECASE | re.DOTALL,
    )
    sanitized = private_key_pattern.sub("<redacted-private-key>", value)
    sanitized = re.sub(
        r"(?i)(bearer\s+)[A-Za-z0-9._~+/=-]+",
        r"\1<redacted>",
        sanitized,
    )
    known_credential_pattern = re.compile(
        r"(?i)\b(?:sk-(?:ant-|proj-)?[A-Za-z0-9_-]{20,}|"
        r"gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|"
        r"AKIA[0-9A-Z]{16})\b"
    )
    sanitized = known_credential_pattern.sub("<redacted>", sanitized)
    secret_pattern = re.compile(
        r"""(?ix)(\b[A-Z0-9_-]*(?:api[_-]?key|authorization|password|passwd|
            secret|token|private[_-]?key)[A-Z0-9_-]*\b["']?\s*[:=]\s*["']?)
            ([^\s,'"]+)"""
    )
    sanitized = secret_pattern.sub(r"\1<redacted>", sanitized)
    if redact_paths:
        absolute_path_pattern = re.compile(
            r"(?<![\w])(?:[A-Za-z]:[\\/][^\s:'\"),]+|"
            r"/(?:[^\s:'\"),]+))"
        )
        sanitized = absolute_path_pattern.sub("<sensitive-path>", sanitized)
    return sanitized


def _manager_for_app(app) -> WebSocketConnectionManager:
    manager = getattr(app.state, "websocket_manager", None)
    if manager is not None:
        return manager
    with _manager_creation_lock:
        manager = getattr(app.state, "websocket_manager", None)
        if manager is None:
            manager = WebSocketConnectionManager.from_environment()
            app.state.websocket_manager = manager
    return manager


def get_websocket_manager(request: Request) -> WebSocketConnectionManager:
    return _manager_for_app(request.app)


def _schedule_event(
    background_tasks: BackgroundTasks,
    manager: WebSocketConnectionManager,
    issue_id: str,
    event_type: str,
    data: dict,
    *,
    issue_list_data: dict | None = None,
) -> None:
    event = {"type": event_type, "data": data}
    issue_list_event = (
        {"type": event_type, "data": issue_list_data}
        if issue_list_data is not None
        else None
    )
    background_tasks.add_task(
        _publish_event_safely,
        manager,
        issue_id,
        event,
        issue_list_event,
    )


async def _publish_event_safely(
    manager: WebSocketConnectionManager,
    issue_id: str,
    event: dict,
    issue_list_event: dict | None,
) -> None:
    try:
        await manager.broadcast(
            issue_id,
            event,
            issue_list_event=issue_list_event,
        )
    except Exception:
        logger.exception("WebSocket event publication failed after commit.")


def _minimal_issue_event_data(issue: IssueResponse) -> dict:
    return {
        "id": issue.id,
        "status": issue.status.value,
        "created_at": issue.created_at,
        "updated_at": issue.updated_at,
    }


def _issue_response(issue) -> IssueResponse:
    values = dict(issue.__dict__)
    values["fingerprint"] = _sanitize_diagnostic_text(values["fingerprint"])
    values["title"] = _sanitize_diagnostic_text(values["title"])
    values["description"] = _sanitize_diagnostic_text(values["description"])
    values["file"] = _sanitize_diagnostic_text(values["file"])
    values["suggested_fix"] = _sanitize_diagnostic_text(values["suggested_fix"])
    values["documentation_url"] = _sanitize_diagnostic_text(
        values["documentation_url"],
        redact_paths=False,
    )
    values["traceback"] = _sanitize_diagnostic_text(values["traceback"])
    return IssueResponse.model_validate(values)


@router.post("", response_model=IssueResponse, status_code=status.HTTP_201_CREATED)
def create_issue(
    request: IssueCreateRequest,
    background_tasks: BackgroundTasks,
    store: Annotated[IssueStore, Depends(get_issue_store)],
    manager: Annotated[
        WebSocketConnectionManager,
        Depends(get_websocket_manager),
    ],
):
    existing_fingerprint = store.build_fingerprint(
        request.diagnostic_type,
        request.diagnostic_code,
        request.file,
        request.line,
        request.description,
    )
    existing = store.get_issue_by_fingerprint(existing_fingerprint)
    if existing is not None:
        return _issue_response(existing)

    try:
        diagnostic = {
            "type": request.diagnostic_type,
            "code": request.diagnostic_code,
            "message": request.description,
            "file": request.file,
            "line": request.line,
            "column": request.column,
            "end_line": request.end_line,
            "end_column": request.end_column,
            "fix": request.suggested_fix,
            "documentation_url": request.documentation_url,
            "traceback": _sanitize_diagnostic_text(request.traceback),
            "status": request.status.value,
        }
        issue, created = store.create_from_diagnostic_with_status(diagnostic)
        if created and request.title != (
            f"{request.diagnostic_code}: {request.description}"
        )[:200]:
            issue = store.update_issue(
                issue.id,
                title=request.title,
                description=_sanitize_diagnostic_text(request.description),
            )
            if issue is None:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Issue not found.",
                )
        response = _issue_response(issue)
    except HTTPException:
        raise
    except ValueError as error:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(error),
        ) from error
    except Exception as error:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="The issue could not be stored.",
        ) from error

    if created:
        _schedule_event(
            background_tasks,
            manager,
            issue.id,
            "issue.created",
            response.model_dump(mode="json"),
            issue_list_data=_minimal_issue_event_data(response),
        )
    return response


@router.get("", response_model=IssueListResponse)
def list_issues(
    issue_status: Annotated[
        IssueStatus | None,
        Query(alias="status"),
    ] = None,
    diagnostic_type: Annotated[
        str | None,
        Query(max_length=100),
    ] = None,
    limit: Annotated[int, Query(ge=1, le=MAX_LIST_LIMIT)] = 100,
    offset: Annotated[int, Query(ge=0)] = 0,
    store: Annotated[IssueStore, Depends(get_issue_store)] = None,
):
    try:
        issues = store.list_issues(
            status=issue_status.value if issue_status else None,
            diagnostic_type=diagnostic_type,
            limit=limit,
            offset=offset,
        )
        return IssueListResponse(issues=[_issue_response(issue) for issue in issues])
    except ValueError as error:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(error),
        ) from error
    except Exception as error:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Issues could not be retrieved.",
        ) from error


@router.get("/summary", response_model=IssueSummaryResponse)
def get_issue_summary(
    store: Annotated[IssueStore, Depends(get_issue_store)],
):
    try:
        summary = store.get_issue_summary()
        return IssueSummaryResponse.model_validate(summary.__dict__)
    except (sqlite3.Error, ValidationError) as error:
        logger.error(
            "Issue summary retrieval failed (%s).",
            type(error).__name__,
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Issue summary could not be retrieved.",
        ) from None


@router.get("/{issue_id}", response_model=IssueResponse)
def get_issue(
    issue_id: str,
    store: Annotated[IssueStore, Depends(get_issue_store)],
):
    try:
        issue = store.get_issue(issue_id)
    except Exception as error:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="The issue could not be retrieved.",
        ) from error
    if issue is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Issue not found.",
        )
    return _issue_response(issue)


@router.post(
    "/{issue_id}/explain",
    response_model=IssueExplanationResponse,
)
async def explain_issue(
    issue_id: str,
    store: Annotated[IssueStore, Depends(get_issue_store)],
    service: Annotated[AIServiceProtocol | None, Depends(get_ai_service)],
):
    try:
        issue = await run_in_threadpool(store.get_issue, issue_id)
    except Exception as error:  # noqa: BLE001
        logger.error(
            "Issue lookup for explanation failed (%s).",
            type(error).__name__,
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="The issue could not be retrieved.",
        ) from None

    if issue is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Issue not found.",
        )

    try:
        return await asyncio.wait_for(
            run_in_threadpool(
                create_issue_explanation,
                issue,
                service,
                _sanitize_diagnostic_text,
            ),
            timeout=AI_EXPLANATION_TIMEOUT_SECONDS,
        )
    except AIExplanationInputTooLarge:
        raise HTTPException(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            detail="Saved diagnostics exceed the explanation input limit.",
        ) from None
    except AIExplanationUnavailable:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Mock AI explanations are unavailable.",
        ) from None
    except AIExplanationRateLimited:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="The explanation service is temporarily rate-limited.",
        ) from None
    except (AIExplanationTimeout, TimeoutError):
        raise HTTPException(
            status_code=status.HTTP_504_GATEWAY_TIMEOUT,
            detail="The explanation request timed out.",
        ) from None
    except AIExplanationInvalidResponse:
        logger.error("AI explanation service returned an invalid response.")
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="The explanation service returned an invalid response.",
        ) from None
    except AIExplanationError as error:
        logger.error(
            "AI explanation service failed (%s).",
            type(error).__name__,
        )
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="The explanation could not be generated.",
        ) from None
    except Exception as error:  # noqa: BLE001
        logger.error(
            "Unexpected issue explanation failure (%s).",
            type(error).__name__,
        )
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="The explanation could not be generated.",
        ) from None


@router.patch("/{issue_id}", response_model=IssueResponse)
def update_issue(
    issue_id: str,
    request: IssueUpdateRequest,
    background_tasks: BackgroundTasks,
    store: Annotated[IssueStore, Depends(get_issue_store)],
    manager: Annotated[
        WebSocketConnectionManager,
        Depends(get_websocket_manager),
    ],
):
    try:
        issue = store.update_issue(issue_id, status=request.status.value)
    except ValueError as error:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(error),
        ) from error
    except Exception as error:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="The issue could not be updated.",
        ) from error
    if issue is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Issue not found.",
        )
    response = _issue_response(issue)
    _schedule_event(
        background_tasks,
        manager,
        issue.id,
        "issue.updated",
        response.model_dump(mode="json"),
        issue_list_data=_minimal_issue_event_data(response),
    )
    return response


@router.post(
    "/{issue_id}/snippets",
    response_model=CodeSnippetResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_code_snippet(
    issue_id: str,
    request: CodeSnippetCreateRequest,
    background_tasks: BackgroundTasks,
    store: Annotated[CodeSnippetStore, Depends(get_code_snippet_store)],
    manager: Annotated[
        WebSocketConnectionManager,
        Depends(get_websocket_manager),
    ],
):
    try:
        snippet = store.create_snippet(
            issue_id=issue_id,
            author=request.author,
            language=request.language,
            filename=request.filename,
            content=request.content,
        )
    except Exception as error:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="The code snippet could not be stored.",
        ) from error

    if snippet is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Issue not found.",
        )
    response = CodeSnippetResponse.model_validate(snippet.__dict__)
    _schedule_event(
        background_tasks,
        manager,
        issue_id,
        "snippet.created",
        response.model_dump(mode="json"),
    )
    return response


@router.get(
    "/{issue_id}/snippets",
    response_model=CodeSnippetListResponse,
)
def list_code_snippets(
    issue_id: str,
    limit: Annotated[
        int,
        Query(ge=1, le=MAX_SNIPPET_LIST_LIMIT),
    ] = 50,
    offset: Annotated[
        int,
        Query(ge=0, le=MAX_SNIPPET_OFFSET),
    ] = 0,
    store: Annotated[CodeSnippetStore, Depends(get_code_snippet_store)] = None,
):
    try:
        snippets = store.list_snippets(issue_id, limit=limit, offset=offset)
    except ValueError as error:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Invalid pagination parameters.",
        ) from error
    except Exception as error:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Code snippets could not be retrieved.",
        ) from error

    if snippets is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Issue not found.",
        )
    return CodeSnippetListResponse(
        snippets=[
            CodeSnippetResponse.model_validate(snippet.__dict__)
            for snippet in snippets
        ]
    )


@router.post(
    "/{issue_id}/comments",
    response_model=CommentResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_comment(
    issue_id: str,
    request: CommentCreateRequest,
    background_tasks: BackgroundTasks,
    store: Annotated[IssueStore, Depends(get_issue_store)],
    manager: Annotated[
        WebSocketConnectionManager,
        Depends(get_websocket_manager),
    ],
):
    try:
        comment = store.add_comment(
            issue_id,
            request.body,
            author=request.author,
        )
    except ValueError as error:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Invalid comment submission.",
        ) from error
    except Exception as error:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="The comment could not be stored.",
        ) from error

    if comment is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Issue not found.",
        )
    response = CommentResponse.model_validate(comment.__dict__)
    _schedule_event(
        background_tasks,
        manager,
        issue_id,
        "comment.created",
        response.model_dump(mode="json"),
    )
    return response


@router.get(
    "/{issue_id}/comments",
    response_model=CommentListResponse,
)
def list_comments(
    issue_id: str,
    limit: Annotated[
        int,
        Query(ge=1, le=MAX_COMMENT_LIST_LIMIT),
    ] = 50,
    offset: Annotated[
        int,
        Query(ge=0, le=MAX_COMMENT_OFFSET),
    ] = 0,
    store: Annotated[IssueStore, Depends(get_issue_store)] = None,
):
    try:
        issue = store.get_issue(issue_id)
        if issue is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Issue not found.",
            )
        comments = store.list_comments(
            issue_id,
            limit=limit,
            offset=offset,
        )
    except HTTPException:
        raise
    except ValueError as error:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Invalid pagination parameters.",
        ) from error
    except Exception as error:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Comments could not be retrieved.",
        ) from error

    return CommentListResponse(
        comments=[
            CommentResponse.model_validate(comment.__dict__)
            for comment in comments
        ]
    )


async def _serve_subscription(
    websocket: WebSocket,
    manager: WebSocketConnectionManager,
    *,
    issue_id: str | None = None,
) -> None:
    if not manager.is_origin_allowed(websocket.headers.get("origin")):
        await websocket.close(code=1008, reason="Origin is not allowed.")
        return

    if issue_id is not None:
        store = getattr(websocket.app.state, "issue_store_override", None)
        try:
            if store is None:
                store = await run_in_threadpool(IssueStore)
            issue = await run_in_threadpool(store.get_issue, issue_id)
        except Exception:
            logger.exception("Could not verify issue for WebSocket subscription.")
            await websocket.close(code=1011, reason="Issue check failed.")
            return
        if issue is None:
            await websocket.close(code=1008, reason="Issue is not available.")
            return

    connection = await manager.connect(websocket, issue_id=issue_id)
    if connection is None:
        await websocket.close(code=1013, reason="Connection limit reached.")
        return

    try:
        while True:
            message = await websocket.receive()
            if message["type"] == "websocket.disconnect":
                break
            await websocket.close(
                code=1003,
                reason="This WebSocket only sends notifications.",
            )
            break
    except WebSocketDisconnect:
        pass
    finally:
        await manager.disconnect(connection)


@router.websocket("/ws")
async def issue_list_websocket(websocket: WebSocket) -> None:
    manager = _manager_for_app(websocket.app)
    await _serve_subscription(websocket, manager)


@router.websocket("/{issue_id}/ws")
async def issue_websocket(websocket: WebSocket, issue_id: str) -> None:
    manager = _manager_for_app(websocket.app)
    await _serve_subscription(websocket, manager, issue_id=issue_id)
