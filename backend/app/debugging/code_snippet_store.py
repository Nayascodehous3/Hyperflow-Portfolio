import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from .database import database_connection, initialize_database


def _utc_timestamp() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")


@dataclass(frozen=True)
class CodeSnippet:
    id: str
    issue_id: str
    author: str
    language: str
    filename: str
    content: str
    created_at: str


def _snippet_from_row(row) -> CodeSnippet:
    return CodeSnippet(
        id=row["id"],
        issue_id=row["issue_id"],
        author=row["author"],
        language=row["language"],
        filename=row["filename"],
        content=row["content"],
        created_at=row["created_at"],
    )


class CodeSnippetStore:
    def __init__(self, database_path: str | Path | None = None):
        self.database_path = initialize_database(database_path)

    def create_snippet(
        self,
        *,
        issue_id: str,
        author: str,
        language: str,
        filename: str,
        content: str,
    ) -> CodeSnippet | None:
        snippet_id = str(uuid.uuid4())
        created_at = _utc_timestamp()

        with database_connection(self.database_path) as connection, connection:
            issue = connection.execute(
                "SELECT id FROM issues WHERE id = ?",
                (issue_id,),
            ).fetchone()
            if issue is None:
                return None

            connection.execute(
                """
                INSERT INTO code_snippets (
                    id, issue_id, author, language, filename, content, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    snippet_id,
                    issue_id,
                    author,
                    language,
                    filename,
                    content,
                    created_at,
                ),
            )
            row = connection.execute(
                "SELECT * FROM code_snippets WHERE id = ?",
                (snippet_id,),
            ).fetchone()

        return _snippet_from_row(row)

    def list_snippets(
        self,
        issue_id: str,
        *,
        limit: int = 50,
        offset: int = 0,
    ) -> list[CodeSnippet] | None:
        if limit < 1 or limit > 100:
            raise ValueError("limit must be between 1 and 100")
        if offset < 0 or offset > 1_000_000:
            raise ValueError("offset must be between 0 and 1000000")

        with database_connection(self.database_path) as connection:
            issue = connection.execute(
                "SELECT id FROM issues WHERE id = ?",
                (issue_id,),
            ).fetchone()
            if issue is None:
                return None

            rows = connection.execute(
                """
                SELECT * FROM code_snippets
                WHERE issue_id = ?
                ORDER BY created_at ASC, id ASC
                LIMIT ? OFFSET ?
                """,
                (issue_id, limit, offset),
            ).fetchall()
        return [_snippet_from_row(row) for row in rows]
