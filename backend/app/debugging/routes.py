import re
from typing import Annotated

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Query,
    Request,
    status,
)
from fastapi.exceptions import RequestValidationError
from fastapi.routing import APIRoute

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
    IssueListResponse,
    IssueResponse,
    IssueStatus,
    IssueUpdateRequest,
)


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


def _sanitize_diagnostic_text(value: str | None) -> str | None:
    if value is None:
        return None
    sanitized = value
    sanitized = re.sub(
        r"(?i)(bearer\s+)[A-Za-z0-9._~+/=-]+",
        r"\1<redacted>",
        sanitized,
    )
    secret_pattern = re.compile(
        r"(?i)\b(api[_-]?key|authorization|password|passwd|secret|token)"
        r"(\s*[:=]\s*)([^\s,'\"]+)"
    )
    sanitized = secret_pattern.sub(r"\1\2<redacted>", sanitized)
    absolute_path_pattern = re.compile(
        r"(?<![\w])(?:[A-Za-z]:[\\/][^\s:'\"),]+|"
        r"/(?:[^\s:'\"),]+))"
    )
    return absolute_path_pattern.sub("<sensitive-path>", sanitized)


def _issue_response(issue) -> IssueResponse:
    values = dict(issue.__dict__)
    values["description"] = _sanitize_diagnostic_text(values["description"])
    values["suggested_fix"] = _sanitize_diagnostic_text(values["suggested_fix"])
    values["traceback"] = _sanitize_diagnostic_text(values["traceback"])
    return IssueResponse.model_validate(values)


@router.post("", response_model=IssueResponse, status_code=status.HTTP_201_CREATED)
def create_issue(
    request: IssueCreateRequest,
    store: Annotated[IssueStore, Depends(get_issue_store)],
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
        issue = store.create_from_diagnostic(diagnostic)
        if request.title != f"{request.diagnostic_code}: {request.description}"[:200]:
            issue = store.update_issue(
                issue.id,
                title=request.title,
                description=_sanitize_diagnostic_text(request.description),
            )
        return _issue_response(issue)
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


@router.patch("/{issue_id}", response_model=IssueResponse)
def update_issue(
    issue_id: str,
    request: IssueUpdateRequest,
    store: Annotated[IssueStore, Depends(get_issue_store)],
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
    return _issue_response(issue)


@router.post(
    "/{issue_id}/snippets",
    response_model=CodeSnippetResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_code_snippet(
    issue_id: str,
    request: CodeSnippetCreateRequest,
    store: Annotated[CodeSnippetStore, Depends(get_code_snippet_store)],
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
    return CodeSnippetResponse.model_validate(snippet.__dict__)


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
    store: Annotated[IssueStore, Depends(get_issue_store)],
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
    return CommentResponse.model_validate(comment.__dict__)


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
