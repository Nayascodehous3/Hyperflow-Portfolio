import tempfile
import unittest
from pathlib import Path

from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.app.ai.router import ai_service as shared_ai_service
from backend.app.ai.schemas import ErrorExplainRequest, ErrorExplainResponse
from backend.app.debugging.ai_explanation import get_ai_service
from backend.app.debugging.issue_store import IssueStore
from backend.app.debugging.routes import get_issue_store, router


class MockAIService:
    def __init__(self, response=None, error=None, *, use_mock=True):
        self.response = response or ErrorExplainResponse(
            root_cause="The saved diagnostic identifies an error.",
            plain_english_explanation="This is a mock explanation for testing.",
            suggested_fix_code="Review the saved diagnostic before changing code.",
        )
        self.error = error
        self.use_mock = use_mock
        self.requests = []

    def explain_error(self, request: ErrorExplainRequest):
        self.requests.append(request)
        if self.error is not None:
            raise self.error
        return self.response


class IssueExplanationRouteTests(unittest.TestCase):
    def setUp(self):
        self.temporary_directory = tempfile.TemporaryDirectory()
        database_path = Path(self.temporary_directory.name) / "explanations.sqlite3"
        self.store = IssueStore(database_path)
        self.service = MockAIService()
        self.app = FastAPI()
        self.app.include_router(router)
        self.app.dependency_overrides[get_issue_store] = lambda: self.store
        self.app.dependency_overrides[get_ai_service] = lambda: self.service
        self.client = TestClient(self.app)

    def tearDown(self):
        self.client.close()
        self.temporary_directory.cleanup()

    def create_issue(self, **overrides):
        values = {
            "title": "Saved diagnostic",
            "description": "A saved diagnostic message.",
            "diagnostic_type": "static_analysis",
            "diagnostic_code": "F821",
            "file": "src/train.py",
            "line": 12,
        }
        values.update(overrides)
        return self.store.create_issue(**values)

    def test_dependency_reuses_shared_ai_service_instance(self):
        self.assertIs(get_ai_service(), shared_ai_service)

    def explain(self, issue_id):
        return self.client.post(f"/api/issues/{issue_id}/explain")

    def test_static_diagnostic_uses_saved_issue_and_maps_mock_response(self):
        issue = self.create_issue(
            title="F821 undefined name",
            description="Undefined name `missing_value`.",
        )

        response = self.explain(issue.id)

        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body["issue_id"], issue.id)
        self.assertEqual(body["root_cause"], "The saved diagnostic identifies an error.")
        self.assertEqual(
            body["explanation"],
            "This is a mock explanation for testing.",
        )
        self.assertEqual(
            body["suggested_fix"],
            "Review the saved diagnostic before changing code.",
        )
        self.assertEqual(body["prevention_tips"], [])
        self.assertEqual(body["provider"], "mock")
        self.assertTrue(body["generated_at"].endswith("Z"))
        self.assertIsNotNone(self.store.get_issue(issue.id))
        self.assertEqual(len(self.service.requests), 1)
        request = self.service.requests[0]
        self.assertEqual(request.code_snippet, "")
        self.assertEqual(request.author, "saved issue")
        self.assertIn("F821", request.error_trace)
        self.assertIn("missing_value", request.error_trace)
        self.assertIn("src/train.py", request.error_trace)
        self.assertEqual(self.store.get_issue(issue.id).status, "open")

    def test_runtime_diagnostic_sanitizes_credentials_and_absolute_paths(self):
        issue = self.create_issue(
            diagnostic_type="runtime_error",
            diagnostic_code="ValueError",
            description=(
                'token=diagnostic-token-value "api_key": "json-secret-value" '
                "sk-ant-123456789012345678901234"
            ),
            file=r"C:\Users\Alice\private\model.py",
            traceback=(
                "Traceback at C:\\Users\\Alice\\private\\model.py "
                "with Bearer very.secret.token.value\n"
                "-----BEGIN PRIVATE KEY-----\nprivate-key-data\n"
                "-----END PRIVATE KEY-----"
            ),
        )

        response = self.explain(issue.id)

        self.assertEqual(response.status_code, 200)
        sent = self.service.requests[0].error_trace
        self.assertNotIn("diagnostic-token-value", sent)
        self.assertNotIn("json-secret-value", sent)
        self.assertNotIn("sk-ant-123456789012345678901234", sent)
        self.assertNotIn("very.secret.token.value", sent)
        self.assertNotIn("private-key-data", sent)
        self.assertNotIn(r"C:\Users\Alice\private\model.py", sent)
        self.assertIn("<redacted>", sent)
        self.assertIn("<redacted-private-key>", sent)
        self.assertIn("<sensitive-path>", sent)
        self.assertIn("UNTRUSTED_DIAGNOSTIC_DATA", sent)

    def test_ml_diagnostic_is_passed_to_existing_explanation_service(self):
        issue = self.create_issue(
            title="NaN values in feature matrix",
            description="ValueError: Input X contains NaN values.",
            diagnostic_type="machine_learning",
            diagnostic_code="ValueError",
        )

        response = self.explain(issue.id)

        self.assertEqual(response.status_code, 200)
        self.assertIn("NaN values", self.service.requests[0].error_trace)

    def test_unknown_issue_returns_404_without_calling_ai(self):
        response = self.explain("missing-issue-id")

        self.assertEqual(response.status_code, 404)
        self.assertEqual(self.service.requests, [])

    def test_unavailable_ai_service_returns_503(self):
        issue = self.create_issue()
        self.app.dependency_overrides[get_ai_service] = lambda: None

        response = self.explain(issue.id)

        self.assertEqual(response.status_code, 503)

    def test_live_mode_is_blocked_without_calling_provider(self):
        issue = self.create_issue()
        self.service = MockAIService(
            error=AssertionError("external provider must not be called"),
            use_mock=False,
        )

        response = self.explain(issue.id)

        self.assertEqual(response.status_code, 503)
        self.assertEqual(self.service.requests, [])
        self.assertNotIn("external provider", response.text)

    def test_oversized_saved_diagnostic_is_rejected_before_service_call(self):
        issue = self.create_issue(description="x" * 4_001)

        response = self.explain(issue.id)

        self.assertEqual(response.status_code, 413)
        self.assertEqual(self.service.requests, [])

    def test_combined_diagnostic_context_limit_is_enforced(self):
        issue = self.create_issue(
            description="d" * 4_000,
            traceback="t" * 4_000,
        )

        response = self.explain(issue.id)

        self.assertEqual(response.status_code, 413)
        self.assertEqual(self.service.requests, [])

    def test_timeout_returns_generic_gateway_timeout(self):
        issue = self.create_issue()
        self.service = MockAIService(error=TimeoutError("private timeout detail"))

        response = self.explain(issue.id)

        self.assertEqual(response.status_code, 504)
        self.assertNotIn("private timeout detail", response.text)

    def test_malformed_ai_response_is_not_exposed(self):
        issue = self.create_issue()
        self.service = MockAIService(
            response={"root_cause": "secret=must-not-leak"}
        )

        response = self.explain(issue.id)

        self.assertEqual(response.status_code, 502)
        self.assertNotIn("must-not-leak", response.text)

    def test_unexpected_service_failure_returns_generic_error(self):
        issue = self.create_issue()
        self.service = MockAIService(error=RuntimeError("private failure detail"))

        response = self.explain(issue.id)

        self.assertEqual(response.status_code, 502)
        self.assertNotIn("private failure detail", response.text)

    def test_rate_limit_returns_temporary_service_unavailable(self):
        class RateLimitedError(Exception):
            status_code = 429

        issue = self.create_issue()
        self.service = MockAIService(error=RateLimitedError("private throttle detail"))

        response = self.explain(issue.id)

        self.assertEqual(response.status_code, 503)
        self.assertNotIn("private throttle detail", response.text)

    def test_route_is_in_openapi(self):
        openapi = self.client.get("/openapi.json").json()

        self.assertIn("/api/issues/{issue_id}/explain", openapi["paths"])
