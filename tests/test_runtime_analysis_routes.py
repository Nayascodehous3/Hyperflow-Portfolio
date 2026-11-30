import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import ValidationError

from backend.app.debugging.issue_store import IssueStore
from backend.app.debugging.routes import (
    get_issue_store,
    router,
    static_analysis_router,
)
from backend.app.debugging.schemas import (
    RuntimeAnalysisRequest,
    RuntimeAnalysisResponse,
)
from backend.app.debugging.websocket_manager import WebSocketConnectionManager

REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
CLEAN_FILE = "demo_fixtures/sample_debug_clean.py"
ERROR_FILE = "demo_fixtures/sample_debug_error.py"
QDA_FAILURE_FILE = "demo_fixtures/qda/07_horrible_qda.py"
RUNTIME_ENDPOINT = "/api/debugging/analyze/runtime"
ENABLE_SETTING = "HYPERFLOW_ENABLE_LOCAL_RUNTIME_ANALYSIS"


class TrackingWebSocketManager(WebSocketConnectionManager):
    def __init__(self, store: IssueStore):
        super().__init__(allowed_origins={"http://localhost:3000"})
        self.store = store
        self.events = []
        self.persisted_before_publish = []

    async def broadcast(
        self,
        issue_id: str,
        issue_event: dict,
        *,
        issue_list_event: dict | None = None,
    ) -> None:
        self.events.append((issue_id, issue_event, issue_list_event))
        self.persisted_before_publish.append(
            self.store.get_issue(issue_id) is not None
        )
        await super().broadcast(
            issue_id,
            issue_event,
            issue_list_event=issue_list_event,
        )


class RuntimeAnalysisRouteTests(unittest.TestCase):
    def setUp(self):
        self.temporary_directory = tempfile.TemporaryDirectory()
        database_path = Path(self.temporary_directory.name) / "runtime.sqlite3"
        self.store = IssueStore(database_path)
        self.app = FastAPI()
        self.app.include_router(router)
        self.app.include_router(static_analysis_router)
        self.app.state.issue_store_override = self.store
        self.manager = TrackingWebSocketManager(self.store)
        self.app.state.websocket_manager = self.manager
        self.app.dependency_overrides[get_issue_store] = lambda: self.store
        self.client = TestClient(
            self.app,
            client=("127.0.0.1", 55000),
        )

    def tearDown(self):
        self.client.close()
        self.temporary_directory.cleanup()

    def analyze(self, file: str):
        with patch.dict(
            os.environ,
            {
                ENABLE_SETTING: "true",
                "HYPERFLOW_WORKSPACE_ROOT": str(REPOSITORY_ROOT),
            },
        ):
            return self.client.post(RUNTIME_ENDPOINT, json={"file": file})

    def test_request_schema_accepts_only_an_approved_filename(self):
        self.assertEqual(
            RuntimeAnalysisRequest.model_validate({"file": CLEAN_FILE}).file,
            CLEAN_FILE,
        )
        with self.assertRaises(ValidationError):
            RuntimeAnalysisRequest.model_validate(
                {"file": CLEAN_FILE, "arguments": ["--anything"]}
            )
        with self.assertRaises(ValidationError):
            RuntimeAnalysisRequest.model_validate({"file": "../secret.py"})

    def test_runtime_analysis_is_disabled_by_default(self):
        with patch.dict(os.environ):
            os.environ.pop(ENABLE_SETTING, None)
            with patch(
                "backend.app.debugging.routes.execute_runtime_file"
            ) as execute:
                response = self.client.post(
                    RUNTIME_ENDPOINT,
                    json={"file": CLEAN_FILE},
                )

        self.assertEqual(response.status_code, 503)
        self.assertNotIn(str(REPOSITORY_ROOT), response.text)
        execute.assert_not_called()
        self.assertEqual(self.store.list_issues(), [])

    def test_non_loopback_clients_are_rejected(self):
        remote_client = TestClient(
            self.app,
            client=("192.0.2.20", 55000),
        )
        try:
            with patch.dict(
                os.environ,
                {ENABLE_SETTING: "true"},
            ), patch(
                "backend.app.debugging.routes.execute_runtime_file"
            ) as execute:
                response = remote_client.post(
                    RUNTIME_ENDPOINT,
                    json={"file": CLEAN_FILE},
                )
        finally:
            remote_client.close()

        self.assertEqual(response.status_code, 403)
        execute.assert_not_called()
        self.assertEqual(self.store.list_issues(), [])

    def test_clean_script_returns_completed_without_persistence(self):
        response = self.analyze(CLEAN_FILE)

        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(
            response.json(),
            {
                "file": CLEAN_FILE,
                "outcome": "completed",
                "issue": None,
                "issue_created": False,
            },
        )
        self.assertEqual(self.store.list_issues(), [])
        self.assertEqual(self.manager.events, [])
        self.assertEqual(self.client.get("/api/issues/summary").json()["total_issues"], 0)

    def test_name_error_is_persisted_with_relative_location_and_traceback(self):
        response = self.analyze(ERROR_FILE)

        self.assertEqual(response.status_code, 200, response.text)
        body = response.json()
        issue = body["issue"]
        self.assertEqual(body["outcome"], "runtime_error")
        self.assertTrue(body["issue_created"])
        self.assertEqual(issue["diagnostic_type"], "runtime_error")
        self.assertEqual(issue["diagnostic_code"], "NameError")
        self.assertEqual(issue["file"], ERROR_FILE)
        self.assertEqual(issue["line"], 4)
        self.assertIn("correct_predictions", issue["description"])
        self.assertIn("NameError", issue["traceback"])
        self.assertNotIn(str(REPOSITORY_ROOT), response.text)
        self.assertEqual(self.store.get_issue(issue["id"]).id, issue["id"])
        self.assertEqual(self.client.get("/api/issues").json()["issues"][0]["id"], issue["id"])
        summary = self.client.get("/api/issues/summary").json()
        self.assertEqual(summary["total_issues"], 1)
        self.assertEqual(summary["open_issues"], 1)

    def test_approved_qda_fixture_captures_an_actual_model_error(self):
        response = self.analyze(QDA_FAILURE_FILE)

        self.assertEqual(response.status_code, 200, response.text)
        issue = response.json()["issue"]
        self.assertEqual(response.json()["outcome"], "runtime_error")
        self.assertIn(
            issue["diagnostic_code"],
            {"ValueError", "RuntimeError", "InvalidParameterError"},
        )
        self.assertEqual(issue["file"], QDA_FAILURE_FILE)
        self.assertIsInstance(issue["line"], int)
        self.assertIn("feature", issue["description"].lower())

    def test_duplicate_errors_preserve_issue_and_publish_once(self):
        with self.client.websocket_connect(
            "/api/issues/ws",
            headers={"origin": "http://localhost:3000"},
        ) as websocket:
            first_response = self.analyze(ERROR_FILE)
            self.assertEqual(first_response.status_code, 200, first_response.text)
            first = first_response.json()
            issue = first["issue"]
            event = websocket.receive_json()

            self.assertEqual(event["type"], "issue.created")
            self.assertEqual(event["data"]["id"], issue["id"])
            self.assertEqual(
                set(event["data"]),
                {"id", "status", "created_at", "updated_at"},
            )
            self.assertEqual(len(self.manager.events), 1)
            self.assertEqual(self.manager.persisted_before_publish, [True])

            self.store.update_issue(issue["id"], status="in_progress")
            existing = self.store.get_issue(issue["id"])
            published_count = len(self.manager.events)

            duplicate_response = self.analyze(ERROR_FILE)
            self.assertEqual(duplicate_response.status_code, 200)
            duplicate = duplicate_response.json()
            self.assertEqual(duplicate["outcome"], "runtime_error")
            self.assertFalse(duplicate["issue_created"])
            self.assertEqual(duplicate["issue"]["id"], issue["id"])
            self.assertEqual(duplicate["issue"]["status"], "in_progress")
            self.assertEqual(duplicate["issue"]["created_at"], existing.created_at)
            self.assertEqual(duplicate["issue"]["updated_at"], existing.updated_at)
            self.assertEqual(len(self.manager.events), published_count)

        self.assertEqual(len(self.store.list_issues()), 1)
        summary = self.client.get("/api/issues/summary").json()
        self.assertEqual(summary["total_issues"], 1)
        self.assertEqual(summary["open_issues"], 0)
        self.assertEqual(summary["in_progress_issues"], 1)

    def test_invalid_paths_and_unexpected_fields_are_rejected_without_echo(self):
        rejected_files = (
            r"C:\Users\private\access_token=secret.py",
            "../demo_fixtures/sample_debug_error.py",
            "demo_fixtures/unapproved.py",
            "demo_fixtures/sample_debug_error.txt",
        )
        for file in rejected_files:
            with self.subTest(file=file):
                response = self.analyze(file)
                self.assertEqual(response.status_code, 422)
                self.assertNotIn(file, response.text)

        with patch.dict(
            os.environ,
            {
                ENABLE_SETTING: "true",
                "HYPERFLOW_WORKSPACE_ROOT": str(REPOSITORY_ROOT),
            },
        ):
            response = self.client.post(
                RUNTIME_ENDPOINT,
                json={"file": CLEAN_FILE, "arguments": ["--failure", "shape"]},
            )

        self.assertEqual(response.status_code, 422)
        self.assertNotIn("--failure", response.text)
        self.assertEqual(self.store.list_issues(), [])

    def test_symlink_to_outside_workspace_is_rejected(self):
        temporary_root = Path(self.temporary_directory.name)
        workspace = temporary_root / "workspace"
        fixture_directory = workspace / "demo_fixtures"
        fixture_directory.mkdir(parents=True)
        outside_script = temporary_root / "outside.py"
        outside_script.write_text("raise RuntimeError('outside')\n", encoding="utf-8")
        approved_path = fixture_directory / Path(ERROR_FILE).name
        try:
            approved_path.symlink_to(outside_script)
        except OSError:
            self.skipTest("Symbolic links are not available in this environment")

        try:
            with patch.dict(
                os.environ,
                {
                    ENABLE_SETTING: "true",
                    "HYPERFLOW_WORKSPACE_ROOT": str(workspace),
                },
            ):
                response = self.client.post(
                    RUNTIME_ENDPOINT,
                    json={"file": ERROR_FILE},
                )
        finally:
            approved_path.unlink(missing_ok=True)

        self.assertEqual(response.status_code, 404)
        self.assertNotIn(str(outside_script), response.text)
        self.assertEqual(self.store.list_issues(), [])

    def test_oversized_script_returns_413_without_execution(self):
        with patch.dict(
            os.environ,
            {
                ENABLE_SETTING: "true",
                "HYPERFLOW_WORKSPACE_ROOT": str(REPOSITORY_ROOT),
                "HYPERFLOW_MAX_FILE_SIZE_BYTES": "1",
            },
        ):
            response = self.client.post(
                RUNTIME_ENDPOINT,
                json={"file": ERROR_FILE},
            )

        self.assertEqual(response.status_code, 413)
        self.assertNotIn(str(REPOSITORY_ROOT), response.text)
        self.assertEqual(self.store.list_issues(), [])

    def test_execution_timeout_is_generic_and_does_not_persist(self):
        with patch.dict(
            os.environ,
            {
                ENABLE_SETTING: "true",
                "HYPERFLOW_WORKSPACE_ROOT": str(REPOSITORY_ROOT),
            },
        ), patch(
            "backend.app.debugging.runtime_analyzer.subprocess.run",
            side_effect=subprocess.TimeoutExpired("python", 1),
        ):
            response = self.client.post(
                RUNTIME_ENDPOINT,
                json={"file": CLEAN_FILE},
            )

        self.assertEqual(response.status_code, 504)
        self.assertEqual(response.json(), {"detail": "Runtime analysis timed out."})
        self.assertEqual(self.store.list_issues(), [])
        self.assertEqual(self.manager.events, [])

    def test_infrastructure_failure_is_generic_and_does_not_persist(self):
        sensitive_error = (
            r"C:\Users\private\database_url=postgres://user:password@db.local/app"
        )
        with patch.dict(
            os.environ,
            {
                ENABLE_SETTING: "true",
                "HYPERFLOW_WORKSPACE_ROOT": str(REPOSITORY_ROOT),
            },
        ), patch(
            "backend.app.debugging.runtime_analyzer.subprocess.run",
            side_effect=OSError(sensitive_error),
        ):
            response = self.client.post(
                RUNTIME_ENDPOINT,
                json={"file": CLEAN_FILE},
            )

        self.assertEqual(response.status_code, 500)
        self.assertEqual(
            response.json(),
            {"detail": "Runtime analysis could not be completed."},
        )
        self.assertNotIn("private", response.text)
        self.assertNotIn("password", response.text)
        self.assertEqual(self.store.list_issues(), [])
        self.assertEqual(self.manager.events, [])

    def test_analyzer_output_is_sanitized_before_issue_persistence(self):
        secret_message = (
            "DATABASE_URL=postgres://user:db-password@database.local/private "
            "token=known-secret auth_token=\"two words known-secret\" "
            "at C:\\Users\\private\\source.py"
        )
        analyzer_result = {
            "success": True,
            "category": "runtime_error",
            "file": ERROR_FILE,
            "total_issues": 1,
            "issues": [
                {
                    "type": "runtime_error",
                    "code": "RuntimeError",
                    "message": secret_message,
                    "file": ERROR_FILE,
                    "line": 4,
                }
            ],
            "traceback": (
                "Traceback (most recent call last):\n"
                f'  File "{REPOSITORY_ROOT}\\{ERROR_FILE}", line 4\n'
                f"RuntimeError: {secret_message}"
            ),
            "stdout": "private environment output",
        }
        with patch.dict(
            os.environ,
            {
                ENABLE_SETTING: "true",
                "HYPERFLOW_WORKSPACE_ROOT": str(REPOSITORY_ROOT),
            },
        ), patch(
            "backend.app.debugging.routes.execute_runtime_file",
            return_value=analyzer_result,
        ):
            response = self.client.post(
                RUNTIME_ENDPOINT,
                json={"file": ERROR_FILE},
            )

        self.assertEqual(response.status_code, 200, response.text)
        self.assertNotIn("db-password", response.text)
        self.assertNotIn("known-secret", response.text)
        self.assertNotIn("two words", response.text)
        self.assertNotIn("database.local", response.text)
        self.assertNotIn(str(REPOSITORY_ROOT), response.text)
        self.assertNotIn("private environment output", response.text)
        self.assertEqual(len(self.store.list_issues()), 1)

    def test_malformed_analyzer_success_does_not_persist(self):
        malformed_result = {
            "success": True,
            "category": "runtime_error",
            "file": ERROR_FILE,
            "total_issues": 1,
            "issues": [
                {
                    "type": "runtime_error",
                    "code": "RuntimeError",
                    "message": "failure",
                    "file": "../outside.py",
                    "line": 1,
                }
            ],
            "traceback": "Traceback: failure",
        }
        with patch.dict(
            os.environ,
            {
                ENABLE_SETTING: "true",
                "HYPERFLOW_WORKSPACE_ROOT": str(REPOSITORY_ROOT),
            },
        ), patch(
            "backend.app.debugging.routes.execute_runtime_file",
            return_value=malformed_result,
        ):
            response = self.client.post(
                RUNTIME_ENDPOINT,
                json={"file": ERROR_FILE},
            )

        self.assertEqual(response.status_code, 500)
        self.assertNotIn("../outside.py", response.text)
        self.assertEqual(self.store.list_issues(), [])

    def test_runtime_response_schema_rejects_inconsistent_shapes(self):
        completed = {
            "file": CLEAN_FILE,
            "outcome": "completed",
            "issue": None,
            "issue_created": False,
        }
        self.assertEqual(
            RuntimeAnalysisResponse.model_validate(completed).outcome,
            "completed",
        )
        with self.assertRaises(ValidationError):
            RuntimeAnalysisResponse.model_validate(
                {**completed, "issue_created": True}
            )
        with self.assertRaises(ValidationError):
            RuntimeAnalysisResponse.model_validate(
                {**completed, "unexpected": "field"}
            )
