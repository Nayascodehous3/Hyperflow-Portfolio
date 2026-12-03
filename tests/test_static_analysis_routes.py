import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import ValidationError

from backend.app.debugging.issue_store import IssueStore
from backend.app.debugging.routes import get_issue_store, static_analysis_router
from backend.app.debugging.schemas import StaticAnalysisResponse
from backend.app.debugging.websocket_manager import WebSocketConnectionManager

REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
ERROR_FIXTURE = "demo_fixtures/sample_debug_error.py"
CLEAN_FIXTURE = "demo_fixtures/sample_debug_clean.py"


class StaticAnalysisRouteTests(unittest.TestCase):
    def setUp(self):
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.database_path = (
            Path(self.temporary_directory.name) / "static_analysis.sqlite3"
        )
        self.store = IssueStore(self.database_path)
        self.app = FastAPI()
        self.app.include_router(static_analysis_router)
        self.app.state.issue_store_override = self.store
        self.app.state.websocket_manager = WebSocketConnectionManager(
            allowed_origins={"http://localhost:3000"}
        )
        self.app.dependency_overrides[get_issue_store] = lambda: self.store
        self.client = TestClient(self.app)

    def tearDown(self):
        self.client.close()
        self.temporary_directory.cleanup()

    def analyze(self, file: str):
        return self.client.post(
            "/api/debugging/analyze/static",
            json={"file": file},
        )

    def test_real_ruff_diagnostics_are_persisted_with_mapped_fields(self):
        response = self.analyze(ERROR_FIXTURE)

        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(
            set(body),
            {
                "file",
                "diagnostics_found",
                "new_issue_count",
                "existing_issue_count",
                "issues",
            },
        )
        self.assertEqual(body["file"], ERROR_FIXTURE)
        self.assertGreater(body["diagnostics_found"], 0)
        self.assertEqual(body["new_issue_count"], body["diagnostics_found"])
        self.assertEqual(body["existing_issue_count"], 0)
        self.assertEqual(body["diagnostics_found"], len(body["issues"]))

        issues = body["issues"]
        codes = {issue["diagnostic_code"] for issue in issues}
        self.assertIn("F401", codes)
        self.assertIn("F821", codes)
        unused_import = next(
            issue for issue in issues if issue["diagnostic_code"] == "F401"
        )
        self.assertEqual(unused_import["line"], 1)
        self.assertEqual(unused_import["column"], 8)
        self.assertTrue(unused_import["suggested_fix"])
        self.assertTrue(
            unused_import["documentation_url"].startswith(
                "https://docs.astral.sh/ruff/rules/"
            )
        )
        self.assertTrue(
            all(issue["file"] == ERROR_FIXTURE for issue in issues)
        )
        self.assertEqual(len(self.store.list_issues()), len(issues))
        self.assertNotIn(str(REPOSITORY_ROOT), response.text)

    def test_real_ruff_clean_fixture_creates_nothing(self):
        response = self.analyze(CLEAN_FIXTURE)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json(),
            {
                "file": CLEAN_FIXTURE,
                "diagnostics_found": 0,
                "new_issue_count": 0,
                "existing_issue_count": 0,
                "issues": [],
            },
        )
        self.assertEqual(self.store.list_issues(), [])

    def test_response_schema_rejects_inconsistent_or_extra_fields(self):
        response = {
            "file": CLEAN_FIXTURE,
            "diagnostics_found": 0,
            "new_issue_count": 0,
            "existing_issue_count": 0,
            "issues": [],
        }
        self.assertEqual(
            StaticAnalysisResponse.model_validate(response).diagnostics_found,
            0,
        )

        invalid_responses = (
            {**response, "diagnostics_found": 1},
            {**response, "new_issue_count": True},
            {**response, "extra": "not allowed"},
        )
        for invalid in invalid_responses:
            with self.subTest(invalid=invalid), self.assertRaises(ValidationError):
                StaticAnalysisResponse.model_validate(invalid)

    def test_repeated_analysis_preserves_status_and_issue_identity(self):
        first = self.analyze(ERROR_FIXTURE)
        first_issues = first.json()["issues"]
        self.assertEqual(first.status_code, 200)
        self.assertTrue(first_issues)

        for issue in first_issues:
            self.store.update_issue(issue["id"], status="in_progress")

        repeated = self.analyze(ERROR_FIXTURE)
        repeated_issues = repeated.json()["issues"]

        self.assertEqual(repeated.status_code, 200)
        self.assertEqual(repeated.json()["new_issue_count"], 0)
        self.assertEqual(
            repeated.json()["existing_issue_count"],
            repeated.json()["diagnostics_found"],
        )
        self.assertEqual(
            {issue["id"] for issue in repeated_issues},
            {issue["id"] for issue in first_issues},
        )
        self.assertTrue(
            all(issue["status"] == "in_progress" for issue in repeated_issues)
        )
        self.assertEqual(len(self.store.list_issues()), len(first_issues))

    def test_invalid_paths_and_extra_fields_are_rejected_without_echoing_input(self):
        rejected_values = (
            r"C:\Users\private\access_token=secret.py",
            "../demo_fixtures/sample_debug_error.py",
            "demo_fixtures/qda/01_perfect_qda.py",
            "demo_fixtures/sample_debug_error.txt",
        )
        for value in rejected_values:
            with self.subTest(value=value):
                response = self.client.post(
                    "/api/debugging/analyze/static",
                    json={"file": value},
                )
                self.assertEqual(response.status_code, 422)
                self.assertNotIn(value, response.text)

        extra_field_response = self.client.post(
            "/api/debugging/analyze/static",
            json={
                "file": ERROR_FIXTURE,
                "token": "private-input-value",
            },
        )
        self.assertEqual(extra_field_response.status_code, 422)
        self.assertNotIn("private-input-value", extra_field_response.text)
        self.assertEqual(self.store.list_issues(), [])

    def test_symlink_to_outside_or_unapproved_file_is_rejected(self):
        temporary_root = Path(self.temporary_directory.name)
        workspace = temporary_root / "workspace"
        fixtures = workspace / "demo_fixtures"
        fixtures.mkdir(parents=True)
        outside_file = temporary_root / "outside.py"
        outside_file.write_text("outside_name = 1\n", encoding="utf-8")
        unapproved_file = fixtures / "unapproved.py"
        unapproved_file.write_text("unapproved_name = 1\n", encoding="utf-8")
        approved_path = fixtures / Path(ERROR_FIXTURE).name

        targets = (outside_file, unapproved_file)
        for target in targets:
            with self.subTest(target=target.name):
                try:
                    approved_path.symlink_to(target)
                except OSError:
                    self.skipTest("Symbolic links are not available in this environment")
                try:
                    with patch.dict(
                        os.environ,
                        {"HYPERFLOW_WORKSPACE_ROOT": str(workspace)},
                    ):
                        response = self.analyze(ERROR_FIXTURE)
                finally:
                    approved_path.unlink(missing_ok=True)

                self.assertEqual(response.status_code, 404)
                self.assertNotIn(str(target), response.text)
                self.assertEqual(self.store.list_issues(), [])

    def test_oversized_approved_fixture_returns_413(self):
        workspace = Path(self.temporary_directory.name) / "workspace"
        fixture_path = workspace / ERROR_FIXTURE
        fixture_path.parent.mkdir(parents=True)
        fixture_path.write_text("x = 1\n" * 100, encoding="utf-8")

        with (
            patch.dict(
                os.environ,
                {
                    "HYPERFLOW_WORKSPACE_ROOT": str(workspace),
                    "HYPERFLOW_MAX_FILE_SIZE_BYTES": "32",
                },
            )
        ):
            response = self.analyze(ERROR_FIXTURE)

        self.assertEqual(response.status_code, 413)
        self.assertNotIn(str(workspace), response.text)
        self.assertEqual(self.store.list_issues(), [])

    def test_missing_approved_fixture_returns_404(self):
        workspace = Path(self.temporary_directory.name) / "empty_workspace"
        workspace.mkdir()

        with patch.dict(
            os.environ,
            {"HYPERFLOW_WORKSPACE_ROOT": str(workspace)},
        ):
            response = self.analyze(ERROR_FIXTURE)

        self.assertEqual(response.status_code, 404)
        self.assertEqual(self.store.list_issues(), [])

    def test_analyzer_failures_are_generic_and_never_persist_issues(self):
        failures = (
            ("missing_ruff_dependency", 503),
            ("analysis_timeout", 504),
            ("ruff_configuration_error", 500),
            ("ruff_output_error", 500),
            ("file_too_large", 413),
            ("missing_file", 404),
        )
        for category, expected_status in failures:
            with self.subTest(category=category):
                with patch(
                    "backend.app.debugging.routes.analyze_file",
                    return_value={
                        "success": False,
                        "category": category,
                        "message": "C:\\private\\token=secret subprocess output",
                        "issues": [],
                    },
                ):
                    response = self.analyze(ERROR_FIXTURE)

                self.assertEqual(response.status_code, expected_status)
                self.assertNotIn("C:\\private", response.text)
                self.assertNotIn("secret", response.text)
                self.assertEqual(self.store.list_issues(), [])

    def test_malformed_success_result_does_not_persist_issues(self):
        malformed_result = {
            "success": True,
            "category": "coding_issues_found",
            "file": ERROR_FIXTURE,
            "total_issues": 1,
            "issues": [
                {
                    "type": "static_analysis",
                    "code": "F821",
                    "message": "undefined name",
                    "file": "../unapproved.py",
                    "line": 1,
                    "column": 1,
                    "end_line": 1,
                    "end_column": 2,
                    "fix": None,
                    "documentation_url": None,
                    "status": "open",
                }
            ],
        }
        with patch(
            "backend.app.debugging.routes.analyze_file",
            return_value=malformed_result,
        ):
            response = self.analyze(ERROR_FIXTURE)

        self.assertEqual(response.status_code, 500)
        self.assertNotIn("../unapproved.py", response.text)
        self.assertEqual(self.store.list_issues(), [])

    def test_diagnostic_credentials_and_absolute_paths_are_sanitized_before_storage(self):
        secret = "private-example-token"
        absolute_path = r"C:\Users\private\source.py"
        result = {
            "success": True,
            "category": "coding_issues_found",
            "file": ERROR_FIXTURE,
            "total_issues": 1,
            "issues": [
                {
                    "type": "static_analysis",
                    "code": "F821",
                    "message": f"token={secret} at {absolute_path}",
                    "file": ERROR_FIXTURE,
                    "line": 1,
                    "column": 1,
                    "end_line": 1,
                    "end_column": 2,
                    "fix": {"replacement": absolute_path, "token": secret},
                    "documentation_url": (
                        f"https://docs.astral.sh/ruff/rules/F821?token={secret}"
                    ),
                    "status": "open",
                }
            ],
        }
        with patch(
            "backend.app.debugging.routes.analyze_file",
            return_value=result,
        ):
            response = self.analyze(ERROR_FIXTURE)

        self.assertEqual(response.status_code, 200)
        self.assertNotIn(secret, response.text)
        self.assertNotIn(absolute_path, response.text)
        issue = self.store.list_issues()[0]
        self.assertNotIn(secret, issue.description)
        self.assertNotIn(absolute_path, issue.description)
        self.assertNotIn(secret, issue.suggested_fix)
        self.assertNotIn(absolute_path, issue.suggested_fix)

    def test_database_failure_returns_generic_error_without_partial_issues(self):
        valid_result = {
            "success": True,
            "category": "coding_issues_found",
            "file": ERROR_FIXTURE,
            "total_issues": 1,
            "issues": [
                {
                    "type": "static_analysis",
                    "code": "F821",
                    "message": "undefined name",
                    "file": ERROR_FIXTURE,
                    "line": 1,
                    "column": 1,
                    "end_line": 1,
                    "end_column": 2,
                    "fix": None,
                    "documentation_url": None,
                    "status": "open",
                }
            ],
        }
        with (
            patch(
                "backend.app.debugging.routes.analyze_file",
                return_value=valid_result,
            ),
            patch.object(
                self.store,
                "create_from_static_analyzer_diagnostics",
                side_effect=RuntimeError("private database detail"),
            ),
        ):
            response = self.analyze(ERROR_FIXTURE)

        self.assertEqual(response.status_code, 500)
        self.assertNotIn("private database detail", response.text)
        self.assertEqual(self.store.list_issues(), [])


if __name__ == "__main__":
    unittest.main()
