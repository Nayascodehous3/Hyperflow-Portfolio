import json
import sqlite3
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from .database import database_connection, initialize_database

VALID_STATUSES = frozenset({"open", "in_progress", "resolved", "closed"})


def utc_timestamp() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")


def generate_uuid() -> str:
    return str(uuid.uuid4())


@dataclass(frozen=True)
class Comment:
    id: str
    issue_id: str
    author: str | None
    body: str
    created_at: str
    updated_at: str


@dataclass(frozen=True)
class Issue:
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
    status: str
    suggested_fix: str | None
    documentation_url: str | None
    traceback: str | None
    created_at: str
    updated_at: str
    resolved_at: str | None


@dataclass(frozen=True)
class IssueSummary:
    total_issues: int
    open_issues: int
    in_progress_issues: int
    resolved_issues: int
    closed_issues: int
    resolution_rate: float


def _issue_from_row(row) -> Issue:
    return Issue(
        id=row["id"],
        fingerprint=row["fingerprint"],
        title=row["title"],
        description=row["description"],
        diagnostic_type=row["diagnostic_type"],
        diagnostic_code=row["diagnostic_code"],
        file=row["file"],
        line=row["line"],
        column=row["column"],
        end_line=row["end_line"],
        end_column=row["end_column"],
        status=row["status"],
        suggested_fix=row["suggested_fix"],
        documentation_url=row["documentation_url"],
        traceback=row["traceback"],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
        resolved_at=row["resolved_at"],
    )


def _comment_from_row(row) -> Comment:
    return Comment(
        id=row["id"],
        issue_id=row["issue_id"],
        author=row["author"],
        body=row["body"],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )


class IssueStore:
    def __init__(self, database_path: str | Path | None = None):
        self.database_path = initialize_database(database_path)

    @staticmethod
    def _validate_status(status: str) -> None:
        if status not in VALID_STATUSES:
            valid_values = ", ".join(sorted(VALID_STATUSES))
            raise ValueError(f"Invalid status '{status}'. Expected one of: {valid_values}")

    def create_issue(
        self,
        *,
        title: str,
        description: str,
        diagnostic_type: str | None = None,
        diagnostic_code: str | None = None,
        file: str | None = None,
        line: int | None = None,
        column: int | None = None,
        end_line: int | None = None,
        end_column: int | None = None,
        status: str = "open",
        suggested_fix: str | None = None,
        documentation_url: str | None = None,
        traceback: str | None = None,
        fingerprint: str | None = None,
    ) -> Issue:
        if not title.strip():
            raise ValueError("Issue title cannot be empty.")
        if not description.strip():
            raise ValueError("Issue description cannot be empty.")
        self._validate_status(status)

        fingerprint = fingerprint or self.build_fingerprint(
            diagnostic_type,
            diagnostic_code,
            file,
            line,
            description,
        )
        timestamp = utc_timestamp()

        with database_connection(self.database_path) as connection, connection:
            connection.execute(
                """
                    INSERT INTO issues (
                        id, fingerprint, title, description, diagnostic_type,
                        diagnostic_code, file, line, column, end_line, end_column,
                        status, suggested_fix, documentation_url, traceback,
                        created_at, updated_at, resolved_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                (
                    generate_uuid(),
                    fingerprint,
                    title.strip(),
                    description.strip(),
                    diagnostic_type,
                    diagnostic_code,
                    file,
                    line,
                    column,
                    end_line,
                    end_column,
                    status,
                    suggested_fix,
                    documentation_url,
                    traceback,
                    timestamp,
                    timestamp,
                    timestamp if status in {"resolved", "closed"} else None,
                ),
            )
            row = connection.execute(
                "SELECT * FROM issues WHERE fingerprint = ?",
                (fingerprint,),
            ).fetchone()
        return _issue_from_row(row)

    def get_issue(self, issue_id: str) -> Issue | None:
        with database_connection(self.database_path) as connection:
            row = connection.execute(
                "SELECT * FROM issues WHERE id = ?",
                (issue_id,),
            ).fetchone()
        return _issue_from_row(row) if row else None

    def get_issue_by_fingerprint(self, fingerprint: str) -> Issue | None:
        with database_connection(self.database_path) as connection:
            row = connection.execute(
                "SELECT * FROM issues WHERE fingerprint = ?",
                (fingerprint,),
            ).fetchone()
        return _issue_from_row(row) if row else None

    def list_issues(
        self,
        *,
        status: str | None = None,
        diagnostic_type: str | None = None,
        limit: int = 100,
        offset: int = 0,
    ) -> list[Issue]:
        if status is not None:
            self._validate_status(status)
        if diagnostic_type is not None:
            diagnostic_type = diagnostic_type.strip()
            if not diagnostic_type:
                raise ValueError("diagnostic_type cannot be empty")
        if limit < 1:
            raise ValueError("limit must be at least 1")
        if offset < 0:
            raise ValueError("offset cannot be negative")

        with database_connection(self.database_path) as connection:
            if status is None and diagnostic_type is None:
                rows = connection.execute(
                    """
                    SELECT * FROM issues
                    ORDER BY created_at DESC
                    LIMIT ? OFFSET ?
                    """,
                    (limit, offset),
                ).fetchall()
            elif status is not None and diagnostic_type is None:
                rows = connection.execute(
                    """
                    SELECT * FROM issues
                    WHERE status = ?
                    ORDER BY created_at DESC
                    LIMIT ? OFFSET ?
                    """,
                    (status, limit, offset),
                ).fetchall()
            elif status is None:
                rows = connection.execute(
                    """
                    SELECT * FROM issues
                    WHERE diagnostic_type = ?
                    ORDER BY created_at DESC
                    LIMIT ? OFFSET ?
                    """,
                    (diagnostic_type, limit, offset),
                ).fetchall()
            else:
                rows = connection.execute(
                    """
                    SELECT * FROM issues
                    WHERE status = ? AND diagnostic_type = ?
                    ORDER BY created_at DESC
                    LIMIT ? OFFSET ?
                    """,
                    (status, diagnostic_type, limit, offset),
                ).fetchall()
        return [_issue_from_row(row) for row in rows]

    def get_issue_summary(self) -> IssueSummary:
        with database_connection(self.database_path) as connection:
            row = connection.execute(
                """
                WITH counts AS (
                    SELECT
                        COUNT(*) AS total_issues,
                        COALESCE(SUM(CASE WHEN status = 'open' THEN 1 ELSE 0 END), 0)
                            AS open_issues,
                        COALESCE(SUM(CASE WHEN status = 'in_progress' THEN 1 ELSE 0 END), 0)
                            AS in_progress_issues,
                        COALESCE(SUM(CASE WHEN status = 'resolved' THEN 1 ELSE 0 END), 0)
                            AS resolved_issues,
                        COALESCE(SUM(CASE WHEN status = 'closed' THEN 1 ELSE 0 END), 0)
                            AS closed_issues
                    FROM issues
                )
                SELECT
                    total_issues,
                    open_issues,
                    in_progress_issues,
                    resolved_issues,
                    closed_issues,
                    CASE
                        WHEN total_issues = 0 THEN 0.0
                        ELSE 1.0 * (resolved_issues + closed_issues) / total_issues
                    END AS resolution_rate
                FROM counts
                """
            ).fetchone()
        return IssueSummary(
            total_issues=row["total_issues"],
            open_issues=row["open_issues"],
            in_progress_issues=row["in_progress_issues"],
            resolved_issues=row["resolved_issues"],
            closed_issues=row["closed_issues"],
            resolution_rate=row["resolution_rate"],
        )

    def update_issue(
        self,
        issue_id: str,
        *,
        status: str | None = None,
        title: str | None = None,
        description: str | None = None,
    ) -> Issue | None:
        if status is not None:
            self._validate_status(status)

        updates = []
        parameters = []
        if status is not None:
            updates.append("status = ?")
            parameters.append(status)
            updates.append("resolved_at = ?")
            parameters.append(
                utc_timestamp()
                if status in {"resolved", "closed"}
                else None
            )
        if title is not None:
            if not title.strip():
                raise ValueError("Issue title cannot be empty.")
            updates.append("title = ?")
            parameters.append(title.strip())
        if description is not None:
            if not description.strip():
                raise ValueError("Issue description cannot be empty.")
            updates.append("description = ?")
            parameters.append(description.strip())
        if not updates:
            return self.get_issue(issue_id)

        updates.append("updated_at = ?")
        parameters.append(utc_timestamp())
        parameters.append(issue_id)

        with database_connection(self.database_path) as connection, connection:
            connection.execute(
                f"""
                    UPDATE issues
                    SET {", ".join(updates)}
                    WHERE id = ?
                    """,
                parameters,
            )
            row = connection.execute(
                "SELECT * FROM issues WHERE id = ?",
                (issue_id,),
            ).fetchone()
        return _issue_from_row(row) if row else None

    def add_comment(
        self,
        issue_id: str,
        body: str,
        *,
        author: str | None = None,
    ) -> Comment | None:
        if not isinstance(body, str) or not body.strip():
            raise ValueError("Comment body cannot be empty.")
        if len(body) > 5000:
            raise ValueError("Comment body cannot exceed 5000 characters.")

        if author is not None:
            if not isinstance(author, str) or not author.strip():
                raise ValueError("Comment author cannot be empty.")
            author = author.strip()
            if len(author) > 100:
                raise ValueError("Comment author cannot exceed 100 characters.")

        timestamp = utc_timestamp()
        with database_connection(self.database_path) as connection, connection:
            issue = connection.execute(
                "SELECT id FROM issues WHERE id = ?",
                (issue_id,),
            ).fetchone()
            if issue is None:
                return None

            comment_id = generate_uuid()
            connection.execute(
                """
                    INSERT INTO comments (
                        id, issue_id, author, body, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?)
                    """,
                (
                    comment_id,
                    issue_id,
                    author,
                    body,
                    timestamp,
                    timestamp,
                ),
            )
            row = connection.execute(
                "SELECT * FROM comments WHERE id = ?",
                (comment_id,),
            ).fetchone()
        return _comment_from_row(row)

    def list_comments(
        self,
        issue_id: str,
        *,
        limit: int = 50,
        offset: int = 0,
    ) -> list[Comment]:
        if limit < 1 or limit > 100:
            raise ValueError("limit must be between 1 and 100.")
        if offset < 0 or offset > 1_000_000:
            raise ValueError("offset must be between 0 and 1000000.")

        with database_connection(self.database_path) as connection:
            rows = connection.execute(
                """
                SELECT * FROM comments
                WHERE issue_id = ?
                ORDER BY created_at ASC, id ASC
                LIMIT ? OFFSET ?
                """,
                (issue_id, limit, offset),
            ).fetchall()
        return [_comment_from_row(row) for row in rows]

    @staticmethod
    def build_fingerprint(
        diagnostic_type: str | None,
        diagnostic_code: str | None,
        file: str | None,
        line: int | None,
        description: str,
    ) -> str:
        normalized_message = " ".join(description.lower().split())
        if len(normalized_message) > 240:
            normalized_message = normalized_message[:240]
        return "|".join((
            diagnostic_type or "unknown",
            diagnostic_code or "unknown",
            file or "unknown",
            str(line or ""),
            normalized_message,
        ))

    def create_from_diagnostic(self, diagnostic: dict) -> Issue:
        issue, _ = self.create_from_diagnostic_with_status(diagnostic)
        return issue

    def create_from_diagnostic_with_status(
        self,
        diagnostic: dict,
    ) -> tuple[Issue, bool]:
        with database_connection(self.database_path) as connection, connection:
            connection.execute("BEGIN IMMEDIATE")
            return self._create_from_diagnostic_with_status(
                connection,
                diagnostic,
            )

    def create_from_static_analyzer_diagnostics(
        self,
        diagnostics: list[dict],
    ) -> list[tuple[Issue, bool]]:
        if not isinstance(diagnostics, list):
            raise TypeError("Analyzer diagnostics must be a list.")
        validated_diagnostics = [
            self._validate_static_analyzer_diagnostic(diagnostic)
            for diagnostic in diagnostics
        ]
        if not validated_diagnostics:
            return []

        with database_connection(self.database_path) as connection, connection:
            connection.execute("BEGIN IMMEDIATE")
            return [
                self._create_from_diagnostic_with_status(connection, diagnostic)
                for diagnostic in validated_diagnostics
            ]

    @classmethod
    def _validate_static_analyzer_diagnostic(cls, diagnostic: dict) -> dict:
        if not isinstance(diagnostic, dict):
            raise TypeError("Analyzer diagnostic must be an object.")
        if diagnostic.get("type") != "static_analysis":
            raise ValueError("Analyzer diagnostic type is invalid.")

        code = diagnostic.get("code")
        message = diagnostic.get("message")
        file = diagnostic.get("file")
        if not isinstance(code, str) or not code.strip():
            raise ValueError("Analyzer diagnostic code is invalid.")
        if not isinstance(message, str) or not message.strip():
            raise ValueError("Analyzer diagnostic message is invalid.")
        if not isinstance(file, str) or not file.strip():
            raise ValueError("Analyzer diagnostic file is invalid.")

        for field in ("line", "column", "end_line", "end_column"):
            value = diagnostic.get(field)
            if value is not None and (type(value) is not int or value < 1):
                raise ValueError(f"Analyzer diagnostic {field} is invalid.")

        for field in ("documentation_url", "traceback"):
            value = diagnostic.get(field)
            if value is not None and not isinstance(value, str):
                raise ValueError(f"Analyzer diagnostic {field} is invalid.")

        fix = diagnostic.get("fix")
        if fix is not None and not isinstance(fix, (dict, str)):
            raise ValueError("Analyzer diagnostic fix is invalid.")
        if isinstance(fix, dict):
            json.dumps(fix, sort_keys=True, allow_nan=False)

        diagnostic_status = diagnostic.get("status", "open")
        cls._validate_status(diagnostic_status)
        if diagnostic_status != "open":
            raise ValueError("New analyzer diagnostics must start as open.")
        return dict(diagnostic)

    def _create_from_diagnostic_with_status(
        self,
        connection: sqlite3.Connection,
        diagnostic: dict,
    ) -> tuple[Issue, bool]:
        diagnostic_type = diagnostic.get("type")
        diagnostic_code = diagnostic.get("code")
        file = diagnostic.get("file")
        line = diagnostic.get("line")
        message = diagnostic.get("message") or str(diagnostic_code or "Diagnostic")
        fingerprint = self.build_fingerprint(
            diagnostic_type,
            diagnostic_code,
            file,
            line,
            message,
        )

        existing = connection.execute(
            "SELECT * FROM issues WHERE fingerprint = ?",
            (fingerprint,),
        ).fetchone()
        if existing is not None:
            return _issue_from_row(existing), False

        fix = diagnostic.get("fix")
        suggested_fix = (
            json.dumps(fix, sort_keys=True)
            if isinstance(fix, dict)
            else fix
        )
        title = (
            f"{diagnostic_code}: "
            f"{diagnostic.get('message', 'Debugging issue')}"
        )[:200]
        if not title.strip() or not message.strip():
            raise ValueError("Issue title and description cannot be empty.")
        status = diagnostic.get("status", "open")
        self._validate_status(status)

        timestamp = utc_timestamp()
        issue_id = generate_uuid()
        cursor = connection.execute(
            """
                INSERT INTO issues (
                    id, fingerprint, title, description, diagnostic_type,
                    diagnostic_code, file, line, column, end_line, end_column,
                    status, suggested_fix, documentation_url, traceback,
                    created_at, updated_at, resolved_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(fingerprint) DO NOTHING
            """,
            (
                issue_id,
                fingerprint,
                title.strip(),
                message.strip(),
                diagnostic_type,
                diagnostic_code,
                file,
                line,
                diagnostic.get("column"),
                diagnostic.get("end_line"),
                diagnostic.get("end_column"),
                status,
                suggested_fix,
                diagnostic.get("documentation_url"),
                diagnostic.get("traceback"),
                timestamp,
                timestamp,
                timestamp if status in {"resolved", "closed"} else None,
            ),
        )
        row = connection.execute(
            "SELECT * FROM issues WHERE fingerprint = ?",
            (fingerprint,),
        ).fetchone()
        if row is None:
            raise RuntimeError("Issue creation completed without a stored row.")
        return _issue_from_row(row), cursor.rowcount == 1

    def create_from_analyzer_result(self, result: dict) -> list[Issue]:
        issues = []
        for diagnostic in result.get("issues", []):
            issue_diagnostic = dict(diagnostic)
            issue_diagnostic.setdefault("traceback", result.get("traceback"))
            issues.append(self.create_from_diagnostic(issue_diagnostic))
        return issues
