import math
import re
from enum import Enum
from typing import Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
    model_validator,
)

from .runtime_analyzer import APPROVED_DEMONSTRATION_SCRIPTS


class IssueStatus(str, Enum):
    open = "open"
    in_progress = "in_progress"
    resolved = "resolved"
    closed = "closed"


def _validate_workspace_relative(value: str | None) -> str | None:
    if value is None:
        return None
    normalized = value.strip().replace("\\", "/")
    if not normalized:
        return None
    if normalized.startswith(("/", "~")):
        raise ValueError("file must be workspace-relative")
    if len(normalized) >= 2 and normalized[1] == ":":
        raise ValueError("file must be workspace-relative")
    if ".." in normalized.split("/"):
        raise ValueError("file must not contain directory traversal")
    return normalized


class IssueCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=1, max_length=200)
    description: str = Field(min_length=1, max_length=10000)
    diagnostic_type: str | None = Field(default=None, max_length=100)
    diagnostic_code: str | None = Field(default=None, max_length=100)
    file: str | None = Field(default=None, max_length=1024)
    line: int | None = Field(default=None, ge=1)
    column: int | None = Field(default=None, ge=1)
    end_line: int | None = Field(default=None, ge=1)
    end_column: int | None = Field(default=None, ge=1)
    status: IssueStatus = IssueStatus.open
    suggested_fix: str | None = Field(default=None, max_length=20000)
    documentation_url: str | None = Field(default=None, max_length=2048)
    traceback: str | None = Field(default=None, max_length=20000)

    @field_validator("title", "description")
    @classmethod
    def reject_blank_text(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("value cannot be blank")
        return value.strip()

    @field_validator("file")
    @classmethod
    def validate_file(cls, value: str | None) -> str | None:
        return _validate_workspace_relative(value)

    @field_validator("documentation_url")
    @classmethod
    def validate_documentation_url(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        if not value:
            return None
        if not value.startswith(("https://", "http://")):
            raise ValueError("documentation_url must use HTTP or HTTPS")
        return value


class IssueUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: IssueStatus


class CommentCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    author: str = Field(min_length=1, max_length=100)
    body: str = Field(min_length=1, max_length=10000)

    @field_validator("author", "body")
    @classmethod
    def reject_blank_comment_text(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("value cannot be blank")
        return normalized


class CommentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    issue_id: str
    author: str | None
    body: str
    created_at: str
    updated_at: str


class IssueResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    fingerprint: str
    title: str
    description: str
    diagnostic_type: str | None
    diagnostic_code: str | None
    file: str | None
    line: int | None
    column: int | None
    end_line: int | None
    end_column: int | None
    status: IssueStatus
    suggested_fix: str | None
    documentation_url: str | None
    traceback: str | None
    created_at: str
    updated_at: str
    resolved_at: str | None


class IssueListResponse(BaseModel):
    issues: list[IssueResponse]


class IssueSummaryResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    total_issues: int = Field(ge=0, strict=True)
    open_issues: int = Field(ge=0, strict=True)
    in_progress_issues: int = Field(ge=0, strict=True)
    resolved_issues: int = Field(ge=0, strict=True)
    closed_issues: int = Field(ge=0, strict=True)
    resolution_rate: float = Field(ge=0.0, le=1.0)

    @field_validator("resolution_rate")
    @classmethod
    def validate_finite_resolution_rate(cls, value: float) -> float:
        if not math.isfinite(value):
            raise ValueError("resolution_rate must be finite")
        return value

    @model_validator(mode="after")
    def validate_summary_consistency(self) -> "IssueSummaryResponse":
        status_total = (
            self.open_issues
            + self.in_progress_issues
            + self.resolved_issues
            + self.closed_issues
        )
        if self.total_issues != status_total:
            raise ValueError("total_issues must equal the status counts")

        expected_rate = (
            (self.resolved_issues + self.closed_issues) / self.total_issues
            if self.total_issues
            else 0.0
        )
        if self.resolution_rate != expected_rate:
            raise ValueError("resolution_rate must match the status counts")
        return self


APPROVED_STATIC_ANALYSIS_FILES = frozenset(
    {
        "demo_fixtures/sample_debug_clean.py",
        "demo_fixtures/sample_debug_error.py",
    }
)


class StaticAnalysisRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    file: str = Field(min_length=1, max_length=128)

    @field_validator("file")
    @classmethod
    def validate_approved_file(cls, value: str) -> str:
        if value not in APPROVED_STATIC_ANALYSIS_FILES:
            raise ValueError("file is not an approved demonstration file")
        return value


class StaticAnalysisResponse(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    file: str
    diagnostics_found: int = Field(ge=0, strict=True)
    new_issue_count: int = Field(ge=0, strict=True)
    existing_issue_count: int = Field(ge=0, strict=True)
    issues: list[IssueResponse]

    @field_validator("file")
    @classmethod
    def validate_approved_file(cls, value: str) -> str:
        if value not in APPROVED_STATIC_ANALYSIS_FILES:
            raise ValueError("file is not an approved demonstration file")
        return value

    @model_validator(mode="after")
    def validate_counts(self) -> "StaticAnalysisResponse":
        if (
            self.diagnostics_found
            != self.new_issue_count + self.existing_issue_count
            or self.diagnostics_found != len(self.issues)
        ):
            raise ValueError("analysis counts must match persisted issues")
        return self


class RuntimeAnalysisRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    file: str = Field(
        min_length=1,
        max_length=128,
        json_schema_extra={"enum": sorted(APPROVED_DEMONSTRATION_SCRIPTS)},
    )

    @field_validator("file")
    @classmethod
    def validate_approved_file(cls, value: str) -> str:
        if value not in APPROVED_DEMONSTRATION_SCRIPTS:
            raise ValueError("file is not an approved demonstration script")
        return value


class RuntimeAnalysisResponse(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    file: str
    outcome: Literal["completed", "runtime_error"]
    issue: IssueResponse | None
    issue_created: bool

    @field_validator("file")
    @classmethod
    def validate_approved_file(cls, value: str) -> str:
        if value not in APPROVED_DEMONSTRATION_SCRIPTS:
            raise ValueError("file is not an approved demonstration script")
        return value

    @model_validator(mode="after")
    def validate_outcome(self) -> "RuntimeAnalysisResponse":
        if self.outcome == "completed":
            if self.issue is not None or self.issue_created:
                raise ValueError("completed analysis cannot include an issue")
        elif (
            self.issue is None
            or self.issue.diagnostic_type != "runtime_error"
            or self.issue.file != self.file
        ):
            raise ValueError("runtime errors must include their persisted issue")
        return self


class IssueExplanationResponse(BaseModel):
    issue_id: str
    explanation: str = Field(max_length=5_000)
    root_cause: str = Field(max_length=5_000)
    suggested_fix: str = Field(max_length=5_000)
    prevention_tips: list[str] = Field(default_factory=list, max_length=20)
    provider: Literal["mock"]
    generated_at: str


_PRIVATE_KEY_PATTERN = re.compile(
    r"-----BEGIN (?:[A-Z0-9 ]+ )?PRIVATE KEY-----",
    re.IGNORECASE,
)
_KNOWN_CREDENTIAL_PATTERN = re.compile(
    r"(?i)(?:"
    r"\bsk-(?:ant-|proj-)?[A-Za-z0-9_-]{20,}\b|"
    r"\bgh[pousr]_[A-Za-z0-9]{20,}\b|"
    r"\bgithub_pat_[A-Za-z0-9_]{20,}\b|"
    r"\bAKIA[0-9A-Z]{16}\b|"
    r"\bBearer\s+[A-Za-z0-9._~+/=-]{16,})"
)
_CREDENTIAL_ASSIGNMENT_PATTERN = re.compile(
    r"""(?ix)
    \b(?:api[_-]?key|client[_-]?secret|secret|password|passwd|
       access[_-]?token|auth[_-]?token|private[_-]?key)\b
    \s*[:=]\s*
    (?:
        (['"])(?!your[_-]?|example|sample|placeholder|redacted|changeme|<)
        [^'"\r\n]{8,}\1
      | (?!None\b|False\b|True\b|your[_-]?|example\b|sample\b|placeholder\b)
        [A-Za-z0-9._~+/=-]{12,}
    )
    """
)
_WINDOWS_ABSOLUTE_PATH_PATTERN = re.compile(
    r"(?i)(?<![\w])(?:[A-Z]:[\\/]|\\\\[^\\/\s]+[\\/])"
)
_SENSITIVE_POSIX_PATH_PATTERN = re.compile(
    r"(?i)(?<![\w])/(?:home|users|root|private|mnt|workspace|workspaces|"
    r"tmp|var|etc|opt)/[^\s'\"`]+"
)


def _contains_sensitive_content(value: str) -> bool:
    return any(
        pattern.search(value)
        for pattern in (
            _PRIVATE_KEY_PATTERN,
            _KNOWN_CREDENTIAL_PATTERN,
            _CREDENTIAL_ASSIGNMENT_PATTERN,
            _WINDOWS_ABSOLUTE_PATH_PATTERN,
            _SENSITIVE_POSIX_PATH_PATTERN,
        )
    )


class CodeSnippetCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    author: str = Field(min_length=1, max_length=100)
    language: str = Field(min_length=1, max_length=50)
    filename: str = Field(min_length=1, max_length=255)
    content: str = Field(min_length=1, max_length=20000)

    @field_validator("author", "language")
    @classmethod
    def reject_blank_labels(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("value cannot be blank")
        if _contains_sensitive_content(normalized):
            raise ValueError("value contains recognizable sensitive content")
        return normalized

    @field_validator("filename")
    @classmethod
    def validate_filename(cls, value: str) -> str:
        normalized = value.strip().replace("\\", "/")
        if not normalized:
            raise ValueError("filename cannot be blank")
        if (
            normalized.startswith(("/", "~", "//"))
            or re.match(r"^[A-Za-z]:", normalized)
            or any(part == ".." for part in normalized.split("/"))
            or "\x00" in normalized
        ):
            raise ValueError("filename must be a safe relative path")
        if _contains_sensitive_content(normalized):
            raise ValueError("filename contains recognizable sensitive content")
        return normalized

    @field_validator("content")
    @classmethod
    def validate_content(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("code content cannot be blank")
        if _contains_sensitive_content(value):
            raise ValueError(
                "code contains recognizable credentials or sensitive absolute paths"
            )
        return value


class CodeSnippetResponse(BaseModel):
    id: str
    issue_id: str
    author: str
    language: str
    filename: str
    content: str
    created_at: str


class CodeSnippetListResponse(BaseModel):
    snippets: list[CodeSnippetResponse]


class CommentCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    author: str = Field(min_length=1, max_length=100)
    body: str = Field(min_length=1, max_length=5000)

    @field_validator("author")
    @classmethod
    def validate_author(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("author cannot be blank")
        if _contains_sensitive_content(normalized):
            raise ValueError("author contains recognizable sensitive content")
        return normalized

    @field_validator("body")
    @classmethod
    def validate_body(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("comment body cannot be blank")
        if _contains_sensitive_content(value):
            raise ValueError(
                "comment contains recognizable credentials or sensitive absolute paths"
            )
        return value


class CommentResponse(BaseModel):
    id: str
    issue_id: str
    author: str | None
    body: str
    created_at: str
    updated_at: str


class CommentListResponse(BaseModel):
    comments: list[CommentResponse]
