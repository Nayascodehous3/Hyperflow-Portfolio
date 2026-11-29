import tempfile
import unittest
from pathlib import Path

from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.app.debugging.issue_store import IssueStore
from backend.app.debugging.routes import get_issue_store, router


class IssueRouteTests(unittest.TestCase):
    def setUp(self):
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.database_path = (
            Path(self.temporary_directory.name) / "issue_routes.sqlite3"
        )
        self.store = IssueStore(self.database_path)
        self.app = FastAPI()
        self.app.include_router(router)
        self.app.dependency_overrides[get_issue_store] = lambda: self.store
        self.client = TestClient(self.app)

    def tearDown(self):
        self.client.close()
        self.temporary_directory.cleanup()

    def test_successful_issue_creation_returns_201(self):
        response = self.client.post(
            "/api/issues",
            json={
                "title": "Undefined predictions",
                "description": "NameError: missing variable",
                "diagnostic_type": "runtime_error",
                "diagnostic_code": "NameError",
                "file": "demo_fixtures/sample_debug_error.py",
                "line": 4,
                "status": "open",
            },
        )

        self.assertEqual(response.status_code, 201)
        body = response.json()
        self.assertEqual(body["status"], "open")
        self.assertEqual(body["diagnostic_code"], "NameError")
        self.assertTrue(body["created_at"].endswith("Z"))
        self.assertIsNone(body["resolved_at"])

    def test_issue_listing_and_persistence(self):
        for code in ("F401", "F821"):
            response = self.client.post(
                "/api/issues",
                json={
                    "title": code,
                    "description": f"{code} diagnostic",
                    "diagnostic_type": "static_analysis",
                    "diagnostic_code": code,
                    "file": "demo_fixtures/sample_debug_error.py",
                    "line": 1,
                },
            )
            self.assertEqual(response.status_code, 201)

        response = self.client.get("/api/issues")

        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(len(body["issues"]), 2)
        self.assertEqual(len(self.store.list_issues()), 2)

    def test_individual_issue_retrieval(self):
        created = self.client.post(
            "/api/issues",
            json={
                "title": "Retrieval test",
                "description": "A persisted issue",
            },
        ).json()

        response = self.client.get(f"/api/issues/{created['id']}")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["id"], created["id"])

    def test_status_filtering(self):
        open_issue = self.client.post(
            "/api/issues",
            json={"title": "Open", "description": "Open issue"},
        ).json()
        self.store.update_issue(open_issue["id"], status="resolved")

        response = self.client.get("/api/issues?status=resolved")

        self.assertEqual(response.status_code, 200)
        issues = response.json()["issues"]
        self.assertEqual(len(issues), 1)
        self.assertEqual(issues[0]["status"], "resolved")

    def test_diagnostic_type_filtering(self):
        self.client.post(
            "/api/issues",
            json={
                "title": "Runtime",
                "description": "Runtime issue",
                "diagnostic_type": "runtime_error",
            },
        )
        self.client.post(
            "/api/issues",
            json={
                "title": "Static",
                "description": "Static issue",
                "diagnostic_type": "static_analysis",
            },
        )

        response = self.client.get(
            "/api/issues?diagnostic_type=runtime_error"
        )

        self.assertEqual(response.status_code, 200)
        issues = response.json()["issues"]
        self.assertEqual(len(issues), 1)
        self.assertEqual(issues[0]["diagnostic_type"], "runtime_error")

    def test_status_update_sets_resolution_timestamp(self):
        created = self.client.post(
            "/api/issues",
            json={"title": "Resolve me", "description": "Temporary issue"},
        ).json()

        response = self.client.patch(
            f"/api/issues/{created['id']}",
            json={"status": "resolved"},
        )

        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body["status"], "resolved")
        self.assertIsNotNone(body["resolved_at"])
        self.assertTrue(body["resolved_at"].endswith("Z"))

    def test_invalid_status_returns_422(self):
        response = self.client.patch(
            "/api/issues/not-used",
            json={"status": "invalid"},
        )

        self.assertEqual(response.status_code, 422)

    def test_missing_issue_returns_404(self):
        get_response = self.client.get("/api/issues/not-a-real-id")
        patch_response = self.client.patch(
            "/api/issues/not-a-real-id",
            json={"status": "closed"},
        )

        self.assertEqual(get_response.status_code, 404)
        self.assertEqual(patch_response.status_code, 404)
        self.assertEqual(get_response.json()["detail"], "Issue not found.")

    def test_invalid_request_returns_422(self):
        blank_response = self.client.post(
            "/api/issues",
            json={"title": " ", "description": "Missing title"},
        )
        traversal_response = self.client.post(
            "/api/issues",
            json={
                "title": "Traversal",
                "description": "Invalid file",
                "file": "../outside.py",
            },
        )
        extra_response = self.client.post(
            "/api/issues",
            json={
                "title": "Extra",
                "description": "Extra field",
                "arbitrary_execution": "print('no')",
            },
        )

        self.assertEqual(blank_response.status_code, 422)
        self.assertEqual(traversal_response.status_code, 422)
        self.assertEqual(extra_response.status_code, 422)

    def test_duplicate_diagnostic_returns_existing_issue(self):
        payload = {
            "title": "Unused import",
            "description": "`math` imported but unused",
            "diagnostic_type": "static_analysis",
            "diagnostic_code": "F401",
            "file": "demo_fixtures/sample_debug_error.py",
            "line": 1,
            "column": 8,
        }

        first = self.client.post("/api/issues", json=payload)
        second = self.client.post("/api/issues", json=payload)

        self.assertEqual(first.status_code, 201)
        self.assertEqual(second.status_code, 201)
        self.assertEqual(first.json()["id"], second.json()["id"])
        self.assertEqual(len(self.store.list_issues()), 1)

    def test_absolute_and_secret_values_are_not_returned(self):
        response = self.client.post(
            "/api/issues",
            json={
                "title": "Secret test",
                "description": (
                    "Failed with token=super-secret "
                    "at C:\\Users\\private\\project.py"
                ),
                "traceback": "Authorization: Bearer abc123",
            },
        )

        self.assertEqual(response.status_code, 201)
        body = response.json()
        self.assertNotIn("super-secret", body["description"])
        self.assertNotIn("C:\\Users", body["description"])
        self.assertNotIn("abc123", body["traceback"])

    def test_closed_status_clears_no_timestamps_appropriately(self):
        created = self.client.post(
            "/api/issues",
            json={"title": "Closed", "description": "Close issue"},
        ).json()

        response = self.client.patch(
            f"/api/issues/{created['id']}",
            json={"status": "closed"},
        )

        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body["status"], "closed")
        self.assertIsNotNone(body["resolved_at"])

    def test_persistence_across_store_instances(self):
        created = self.client.post(
            "/api/issues",
            json={"title": "Persistent", "description": "Stored issue"},
        ).json()

        new_store = IssueStore(self.database_path)
        retrieved = new_store.get_issue(created["id"])

        self.assertIsNotNone(retrieved)
        self.assertEqual(retrieved.id, created["id"])


if __name__ == "__main__":
    unittest.main()
