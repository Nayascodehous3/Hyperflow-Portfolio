import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import ValidationError

from backend.app.debugging.issue_store import IssueStore, IssueSummary
from backend.app.debugging.routes import (
    get_issue_store,
    router,
    static_analysis_router,
)
from backend.app.debugging.schemas import IssueSummaryResponse


class IssueSummaryTests(unittest.TestCase):
    def setUp(self):
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.database_path = (
            Path(self.temporary_directory.name) / "issue_summary.sqlite3"
        )
        self.store = IssueStore(self.database_path)
        self.app = FastAPI()
        self.app.include_router(router)
        self.app.include_router(static_analysis_router)
        self.app.dependency_overrides[get_issue_store] = lambda: self.store
        self.client = TestClient(self.app)

    def tearDown(self):
        self.client.close()
        self.temporary_directory.cleanup()

    def create_issue(self, name: str, status: str = "open"):
        return self.store.create_issue(
            title=f"Issue {name}",
            description=f"Summary test issue {name}",
            status=status,
            fingerprint=f"summary-test-{name}",
        )

    def test_empty_database_returns_zero_summary(self):
        response = self.client.get("/api/issues/summary")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json(),
            {
                "total_issues": 0,
                "open_issues": 0,
                "in_progress_issues": 0,
                "resolved_issues": 0,
                "closed_issues": 0,
                "resolution_rate": 0.0,
            },
        )

    def test_each_issue_status_is_counted(self):
        for issue_status in ("open", "in_progress", "resolved", "closed"):
            self.create_issue(issue_status, status=issue_status)

        summary = self.store.get_issue_summary()

        self.assertEqual(summary.total_issues, 4)
        self.assertEqual(summary.open_issues, 1)
        self.assertEqual(summary.in_progress_issues, 1)
        self.assertEqual(summary.resolved_issues, 1)
        self.assertEqual(summary.closed_issues, 1)
        self.assertEqual(summary.resolution_rate, 0.5)

    def test_mixed_statuses_produce_accurate_resolution_rate(self):
        statuses = ("open", "open", "in_progress", "resolved", "closed", "closed")
        for index, issue_status in enumerate(statuses):
            self.create_issue(f"mixed-{index}", status=issue_status)

        summary = self.store.get_issue_summary()

        self.assertEqual(summary.total_issues, 6)
        self.assertEqual(summary.open_issues, 2)
        self.assertEqual(summary.in_progress_issues, 1)
        self.assertEqual(summary.resolved_issues, 1)
        self.assertEqual(summary.closed_issues, 2)
        self.assertEqual(summary.resolution_rate, 0.5)

    def test_all_issues_are_counted_beyond_list_page_limit(self):
        for index in range(101):
            self.create_issue(f"paged-{index}")

        summary = self.store.get_issue_summary()

        self.assertEqual(len(self.store.list_issues(limit=100)), 100)
        self.assertEqual(summary.total_issues, 101)

    def test_duplicate_diagnostics_do_not_inflate_summary(self):
        diagnostic = {
            "type": "static_analysis",
            "code": "F401",
            "message": "unused import in summary test",
            "file": "src/summary_test.py",
            "line": 1,
        }

        first, created_first = self.store.create_from_diagnostic_with_status(
            diagnostic
        )
        duplicate, created_duplicate = (
            self.store.create_from_diagnostic_with_status(diagnostic)
        )

        self.assertTrue(created_first)
        self.assertFalse(created_duplicate)
        self.assertEqual(first.id, duplicate.id)
        self.assertEqual(self.store.get_issue_summary().total_issues, 1)

    def test_status_changes_update_summary_counts(self):
        issue = self.create_issue("status-change")
        self.assertEqual(self.store.get_issue_summary().open_issues, 1)

        self.store.update_issue(issue.id, status="in_progress")
        summary = self.store.get_issue_summary()
        self.assertEqual(summary.open_issues, 0)
        self.assertEqual(summary.in_progress_issues, 1)

        self.store.update_issue(issue.id, status="resolved")
        summary = self.store.get_issue_summary()
        self.assertEqual(summary.resolved_issues, 1)
        self.assertEqual(summary.resolution_rate, 1.0)

        self.store.update_issue(issue.id, status="closed")
        summary = self.store.get_issue_summary()
        self.assertEqual(summary.resolved_issues, 0)
        self.assertEqual(summary.closed_issues, 1)
        self.assertEqual(summary.resolution_rate, 1.0)

    def test_summary_route_precedes_dynamic_issue_route_and_preserves_get(self):
        issue = self.create_issue("route")

        summary_response = self.client.get("/api/issues/summary")
        issue_response = self.client.get(f"/api/issues/{issue.id}")

        self.assertEqual(summary_response.status_code, 200)
        self.assertEqual(
            set(summary_response.json()),
            {
                "total_issues",
                "open_issues",
                "in_progress_issues",
                "resolved_issues",
                "closed_issues",
                "resolution_rate",
            },
        )
        self.assertEqual(issue_response.status_code, 200)
        self.assertEqual(issue_response.json()["id"], issue.id)

    def test_database_failure_returns_generic_safe_error(self):
        with patch.object(
            self.store,
            "get_issue_summary",
            side_effect=sqlite3.OperationalError("sensitive database detail"),
        ):
            response = self.client.get("/api/issues/summary")

        self.assertEqual(response.status_code, 500)
        self.assertEqual(
            response.json(),
            {"detail": "Issue summary could not be retrieved."},
        )
        self.assertNotIn("sensitive database detail", response.text)

    def test_inconsistent_empty_summary_is_not_returned_as_success(self):
        inconsistent_summary = IssueSummary(
            total_issues=0,
            open_issues=0,
            in_progress_issues=0,
            resolved_issues=0,
            closed_issues=0,
            resolution_rate=1.0,
        )
        with patch.object(
            self.store,
            "get_issue_summary",
            return_value=inconsistent_summary,
        ):
            response = self.client.get("/api/issues/summary")

        self.assertEqual(response.status_code, 500)
        self.assertEqual(
            response.json(),
            {"detail": "Issue summary could not be retrieved."},
        )

    def test_static_analysis_creation_updates_dashboard_summary(self):
        diagnostic = {
            "type": "static_analysis",
            "code": "F821",
            "message": "undefined name",
            "file": "demo_fixtures/sample_debug_error.py",
            "line": 1,
            "column": 1,
            "end_line": 1,
            "end_column": 2,
            "fix": None,
            "documentation_url": None,
            "status": "open",
        }
        analyzer_result = {
            "success": True,
            "category": "coding_issues_found",
            "file": "demo_fixtures/sample_debug_error.py",
            "total_issues": 1,
            "issues": [diagnostic],
        }
        before = self.client.get("/api/issues/summary")
        with patch(
            "backend.app.debugging.routes.analyze_file",
            return_value=analyzer_result,
        ):
            analysis_response = self.client.post(
                "/api/debugging/analyze/static",
                json={"file": "demo_fixtures/sample_debug_error.py"},
            )
        after = self.client.get("/api/issues/summary")

        self.assertEqual(before.json()["total_issues"], 0)
        self.assertEqual(analysis_response.status_code, 200)
        self.assertEqual(after.json()["total_issues"], 1)
        self.assertEqual(after.json()["open_issues"], 1)
        self.assertEqual(after.json()["resolution_rate"], 0.0)

    def test_response_schema_rejects_inconsistent_and_extra_fields(self):
        valid = {
            "total_issues": 2,
            "open_issues": 1,
            "in_progress_issues": 0,
            "resolved_issues": 0,
            "closed_issues": 1,
            "resolution_rate": 0.5,
        }
        self.assertEqual(IssueSummaryResponse.model_validate(valid).resolution_rate, 0.5)

        invalid_responses = (
            {**valid, "total_issues": 3},
            {**valid, "resolution_rate": 0.0},
            {**valid, "open_issues": -1},
            {**valid, "open_issues": 1.5},
            {**valid, "total_issues": True},
            {**valid, "resolution_rate": float("nan")},
            {**valid, "diagnostic": "must not be returned"},
        )
        for value in invalid_responses:
            with self.subTest(value=value), self.assertRaises(ValidationError):
                IssueSummaryResponse.model_validate(value)


if __name__ == "__main__":
    unittest.main()
