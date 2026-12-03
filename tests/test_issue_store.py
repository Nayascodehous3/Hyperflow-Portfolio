import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from backend.app.debugging.database import (
    initialize_database,
    resolve_database_path,
)
from backend.app.debugging.issue_store import IssueStore

REPOSITORY_ROOT = Path(__file__).resolve().parents[1]


class IssueStoreTests(unittest.TestCase):
    def setUp(self):
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.database_path = (
            Path(self.temporary_directory.name) / "issues.sqlite3"
        )
        self.store = IssueStore(self.database_path)

    def tearDown(self):
        self.temporary_directory.cleanup()

    def test_database_initializes_directory_and_tables(self):
        nested_path = (
            Path(self.temporary_directory.name) / "nested" / "hyperflow.sqlite3"
        )
        returned_path = initialize_database(nested_path)

        self.assertEqual(returned_path, nested_path.resolve())
        self.assertTrue(nested_path.is_file())

        initialize_database(nested_path)
        connection = sqlite3.connect(nested_path)
        try:
            table_names = {
                row[0]
                for row in connection.execute(
                    "SELECT name FROM sqlite_master WHERE type = 'table'"
                )
            }
        finally:
            connection.close()
        self.assertIn("issues", table_names)
        self.assertIn("comments", table_names)

    def test_environment_database_override_is_used(self):
        override_path = (
            Path(self.temporary_directory.name) / "environment.sqlite3"
        )
        with patch.dict(
            "os.environ",
            {"HYPERFLOW_DATABASE_PATH": str(override_path)},
        ):
            resolved_path = resolve_database_path()

        self.assertEqual(resolved_path, override_path.resolve())

    def test_create_retrieve_and_list_issue(self):
        issue = self.store.create_issue(
            title="Undefined name",
            description="NameError: missing variable",
            diagnostic_type="runtime_error",
            diagnostic_code="NameError",
            file="demo_fixtures/sample_debug_error.py",
            line=4,
        )

        retrieved = self.store.get_issue(issue.id)
        listed = self.store.list_issues()

        self.assertIsNotNone(retrieved)
        self.assertEqual(retrieved.id, issue.id)
        self.assertEqual(retrieved.status, "open")
        self.assertEqual(retrieved.file, "demo_fixtures/sample_debug_error.py")
        self.assertTrue(retrieved.created_at.endswith("Z"))
        self.assertTrue(retrieved.updated_at.endswith("Z"))
        self.assertEqual(len(listed), 1)
        self.assertEqual(len(issue.id), 36)

    def test_update_issue_status_and_timestamp(self):
        issue = self.store.create_issue(
            title="Ruff F401",
            description="Unused import",
            diagnostic_code="F401",
        )

        updated = self.store.update_issue(
            issue.id,
            status="in_progress",
        )

        self.assertEqual(updated.status, "in_progress")
        self.assertIsNone(updated.resolved_at)
        self.assertGreaterEqual(updated.updated_at, issue.updated_at)

        resolved = self.store.update_issue(issue.id, status="resolved")
        self.assertEqual(resolved.status, "resolved")
        self.assertIsNotNone(resolved.resolved_at)

    def test_invalid_status_is_rejected(self):
        issue = self.store.create_issue(
            title="Invalid status test",
            description="This status should not be accepted",
        )

        with self.assertRaises(ValueError):
            self.store.update_issue(issue.id, status="unknown")

    def test_all_supported_status_values_are_accepted(self):
        issue = self.store.create_issue(
            title="Status test",
            description="Test supported statuses",
        )

        for status in ("open", "in_progress", "resolved", "closed"):
            updated = self.store.update_issue(issue.id, status=status)
            self.assertEqual(updated.status, status)

        listed_closed = self.store.list_issues(status="closed")
        self.assertEqual(len(listed_closed), 1)

    def test_comments_are_persisted_and_deleted_with_issue(self):
        issue = self.store.create_issue(
            title="Comment test",
            description="Issue used for comments",
        )

        comment = self.store.add_comment(
            issue.id,
            "I reproduced this locally.",
            author="Member 5",
        )
        comments = self.store.list_comments(issue.id)

        self.assertIsNotNone(comment)
        self.assertEqual(comments[0].issue_id, issue.id)
        self.assertEqual(comments[0].author, "Member 5")
        self.assertTrue(comments[0].created_at.endswith("Z"))

        connection = sqlite3.connect(self.database_path)
        try:
            connection.execute("PRAGMA foreign_keys = ON")
            connection.execute("DELETE FROM issues WHERE id = ?", (issue.id,))
            remaining = connection.execute(
                "SELECT COUNT(*) FROM comments WHERE issue_id = ?",
                (issue.id,),
            ).fetchone()[0]
        finally:
            connection.close()
        self.assertEqual(remaining, 0)

    def test_missing_comment_issue_is_rejected(self):
        comment = self.store.add_comment(
            "not-a-real-issue",
            "This comment must not be stored.",
        )

        self.assertIsNone(comment)

    def test_analyzer_diagnostic_is_converted_and_deduplicated(self):
        diagnostic = {
            "type": "static_analysis",
            "code": "F401",
            "message": "`math` imported but unused",
            "file": "demo_fixtures/sample_debug_error.py",
            "line": 1,
            "column": 8,
            "end_line": 1,
            "end_column": 12,
            "fix": {"applicability": "safe", "edits": []},
            "documentation_url": (
                "https://docs.astral.sh/ruff/rules/unused-import"
            ),
            "status": "open",
        }

        first = self.store.create_from_diagnostic(diagnostic)
        second = self.store.create_from_diagnostic(diagnostic)

        self.assertEqual(first.id, second.id)
        self.assertEqual(len(self.store.list_issues()), 1)
        self.assertEqual(first.diagnostic_code, "F401")
        self.assertIn("applicability", first.suggested_fix)
        self.assertEqual(first.file, "demo_fixtures/sample_debug_error.py")

    def test_static_analyzer_batch_reports_creation_and_preserves_status(self):
        diagnostic = {
            "type": "static_analysis",
            "code": "F401",
            "message": "unused import",
            "file": "demo_fixtures/sample_debug_error.py",
            "line": 1,
            "column": 8,
            "end_line": 1,
            "end_column": 12,
            "fix": {"applicability": "safe", "edits": []},
            "documentation_url": "https://docs.astral.sh/ruff/rules/unused-import/",
            "status": "open",
        }

        first_result = self.store.create_from_static_analyzer_diagnostics(
            [diagnostic]
        )
        self.assertEqual(len(first_result), 1)
        first_issue, first_created = first_result[0]
        self.assertTrue(first_created)

        self.store.update_issue(first_issue.id, status="in_progress")
        repeated_result = self.store.create_from_static_analyzer_diagnostics(
            [diagnostic]
        )

        repeated_issue, repeated_created = repeated_result[0]
        self.assertFalse(repeated_created)
        self.assertEqual(repeated_issue.id, first_issue.id)
        self.assertEqual(repeated_issue.status, "in_progress")
        self.assertEqual(len(self.store.list_issues()), 1)

    def test_static_analyzer_batch_rolls_back_every_insert_on_failure(self):
        diagnostics = [
            {
                "type": "static_analysis",
                "code": "F401",
                "message": "unused import",
                "file": "demo_fixtures/sample_debug_error.py",
                "line": 1,
                "status": "open",
            },
            {
                "type": "static_analysis",
                "code": "F821",
                "message": "undefined name",
                "file": "demo_fixtures/sample_debug_error.py",
                "line": 4,
                "status": "open",
            },
        ]
        connection = sqlite3.connect(self.database_path)
        try:
            connection.execute(
                """
                CREATE TRIGGER reject_f821 BEFORE INSERT ON issues
                WHEN NEW.diagnostic_code = 'F821'
                BEGIN
                    SELECT RAISE(ABORT, 'controlled insert failure');
                END
                """
            )
            connection.commit()
        finally:
            connection.close()

        with self.assertRaises(sqlite3.IntegrityError):
            self.store.create_from_static_analyzer_diagnostics(diagnostics)

        self.assertEqual(self.store.list_issues(), [])

    def test_static_analyzer_batch_validates_all_diagnostics_before_writing(self):
        valid_diagnostic = {
            "type": "static_analysis",
            "code": "F401",
            "message": "unused import",
            "file": "demo_fixtures/sample_debug_error.py",
            "line": 1,
            "status": "open",
        }
        invalid_diagnostic = {
            **valid_diagnostic,
            "code": "",
        }

        with self.assertRaises(ValueError):
            self.store.create_from_static_analyzer_diagnostics(
                [valid_diagnostic, invalid_diagnostic]
            )

        self.assertEqual(self.store.list_issues(), [])

    def test_analyzer_result_converts_runtime_traceback(self):
        result = {
            "success": True,
            "category": "runtime_error",
            "file": "demo_fixtures/sample_debug_error.py",
            "traceback": "Traceback with NameError",
            "issues": [{
                "type": "runtime_error",
                "code": "NameError",
                "message": "name 'correct_predictions' is not defined",
                "file": "demo_fixtures/sample_debug_error.py",
                "line": 4,
                "column": None,
                "end_line": None,
                "end_column": None,
                "status": "open",
            }],
        }

        issues = self.store.create_from_analyzer_result(result)

        self.assertEqual(len(issues), 1)
        self.assertEqual(issues[0].diagnostic_code, "NameError")
        self.assertEqual(issues[0].traceback, "Traceback with NameError")

    def test_foreign_keys_are_enforced(self):
        connection = sqlite3.connect(self.database_path)
        try:
            connection.execute("PRAGMA foreign_keys = ON")
            with self.assertRaises(sqlite3.IntegrityError):
                connection.execute(
                    """
                    INSERT INTO comments (
                        id, issue_id, author, body, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (
                        "comment-id",
                        "missing-issue",
                        None,
                        "Invalid comment",
                        "2026-01-01T00:00:00Z",
                        "2026-01-01T00:00:00Z",
                    ),
                )
        finally:
            connection.close()

    def test_parameterized_queries_store_special_characters(self):
        title = "Title ' OR 1=1 --"
        issue = self.store.create_issue(
            title=title,
            description="Description); DROP TABLE issues; --",
        )

        retrieved = self.store.get_issue(issue.id)
        self.assertEqual(retrieved.title, title)

        connection = sqlite3.connect(self.database_path)
        try:
            table_exists = connection.execute(
                "SELECT COUNT(*) FROM sqlite_master "
                "WHERE type = 'table' AND name = 'issues'"
            ).fetchone()[0]
        finally:
            connection.close()
        self.assertEqual(table_exists, 1)


if __name__ == "__main__":
    unittest.main()
