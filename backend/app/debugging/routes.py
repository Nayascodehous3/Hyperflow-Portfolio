import re
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status

from .issue_store import IssueStore
from .schemas import (
    IssueCreateRequest,
    IssueListResponse,
    IssueResponse,
    IssueStatus,
    IssueUpdateRequest,
)

router = APIRouter(prefix="/api/issues", tags=["Collaborative Debugging"])

MAX_LIST_LIMIT = 100


def get_issue_store(request: Request) -> IssueStore:
    override = getattr(request.app.state, "issue_store_override", None)
    if override is not None:
        return override
    return IssueStore()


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
