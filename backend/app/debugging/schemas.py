from enum import Enum

from pydantic import BaseModel, ConfigDict, Field, field_validator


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
