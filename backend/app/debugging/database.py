import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path

DEFAULT_DATABASE_PATH = (
    Path(__file__).resolve().parents[2] / "data" / "hyperflow.sqlite3"
)

SCHEMA = """
CREATE TABLE IF NOT EXISTS issues (
    id TEXT PRIMARY KEY,
    fingerprint TEXT NOT NULL UNIQUE,
    title TEXT NOT NULL,
    description TEXT NOT NULL,
    diagnostic_type TEXT,
    diagnostic_code TEXT,
    file TEXT,
    line INTEGER,
    column INTEGER,
    end_line INTEGER,
    end_column INTEGER,
    status TEXT NOT NULL DEFAULT 'open'
        CHECK (status IN ('open', 'in_progress', 'resolved', 'closed')),
    suggested_fix TEXT,
    documentation_url TEXT,
    traceback TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    resolved_at TEXT
);

CREATE INDEX IF NOT EXISTS idx_issues_status ON issues(status);
CREATE INDEX IF NOT EXISTS idx_issues_file ON issues(file);
CREATE INDEX IF NOT EXISTS idx_issues_updated_at ON issues(updated_at);

CREATE TABLE IF NOT EXISTS comments (
    id TEXT PRIMARY KEY,
    issue_id TEXT NOT NULL,
    author TEXT,
    body TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    FOREIGN KEY (issue_id) REFERENCES issues(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_comments_issue_id ON comments(issue_id);
CREATE INDEX IF NOT EXISTS idx_comments_issue_created
    ON comments(issue_id, created_at, id);

CREATE TABLE IF NOT EXISTS code_snippets (
    id TEXT PRIMARY KEY,
    issue_id TEXT NOT NULL,
    author TEXT NOT NULL CHECK (length(trim(author)) BETWEEN 1 AND 100),
    language TEXT NOT NULL CHECK (length(trim(language)) BETWEEN 1 AND 50),
    filename TEXT NOT NULL CHECK (length(trim(filename)) BETWEEN 1 AND 255),
    content TEXT NOT NULL CHECK (length(content) BETWEEN 1 AND 20000),
    created_at TEXT NOT NULL,
    FOREIGN KEY (issue_id) REFERENCES issues(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_code_snippets_issue_created
    ON code_snippets(issue_id, created_at, id);
"""


def resolve_database_path(database_path: str | Path | None = None) -> Path:
    if database_path is not None:
        path = Path(database_path).expanduser()
    else:
        configured_path = os.getenv("HYPERFLOW_DATABASE_PATH")
        path = (
            Path(configured_path).expanduser()
            if configured_path
            else DEFAULT_DATABASE_PATH
        )

    if not path.is_absolute():
        path = Path.cwd() / path
    return path.resolve()


@contextmanager
def database_connection(database_path: str | Path | None = None):
    path = resolve_database_path(database_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(path)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    connection.execute("PRAGMA busy_timeout = 5000")
    try:
        yield connection
    finally:
        connection.close()


def initialize_database(database_path: str | Path | None = None) -> Path:
    path = resolve_database_path(database_path)
    with database_connection(path) as connection, connection:
        connection.executescript(SCHEMA)
    return path
