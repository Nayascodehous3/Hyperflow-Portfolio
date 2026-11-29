import tempfile
import unittest
import uuid
from pathlib import Path
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.app.debugging.code_snippet_store import CodeSnippetStore
from backend.app.debugging.database import initialize_database
from backend.app.debugging.issue_store import IssueStore
from backend.app.debugging.routes import (
    get_code_snippet_store,
    router,
)


class CodeSnippetRouteTests(unittest.TestCase):
    def setUp(self):
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.database_path = Path(self.temporary_directory.name) / "snippets.sqlite3"
        self.issue_store = IssueStore(self.database_path)
        self.snippet_store = CodeSnippetStore(self.database_path)
        self.app = FastAPI()
        self.app.include_router(router)
        self.app.dependency_overrides[get_code_snippet_store] = (
            lambda: self.snippet_store
        )
        self.client = TestClient(self.app)

    def tearDown(self):
        self.client.close()
        self.temporary_directory.cleanup()

    def create_issue(self, title="Snippet issue"):
        return self.issue_store.create_issue(
            title=title,
            description=f"Test issue: {title}",
        )

    @staticmethod
    def snippet_payload(**overrides):
        payload = {
            "author": "Member 5",
            "language": "python",
            "filename": "src/train.py",
            "content": "def train():\n    return model.fit(X, y)\n",
        }
        payload.update(overrides)
        return payload

    def test_successful_snippet_creation(self):
        issue = self.create_issue()

        response = self.client.post(
            f"/api/issues/{issue.id}/snippets",
            json=self.snippet_payload(),
        )

        self.assertEqual(response.status_code, 201)
        body = response.json()
        self.assertEqual(body["issue_id"], issue.id)
        self.assertEqual(body["author"], "Member 5")
        self.assertEqual(body["language"], "python")
        self.assertEqual(body["filename"], "src/train.py")

    def test_retrieval_of_multiple_snippets_is_chronological(self):
        issue = self.create_issue()
        timestamps = iter((
            "2026-01-01T00:00:01Z",
            "2026-01-01T00:00:02Z",
        ))

        with patch(
            "backend.app.debugging.code_snippet_store._utc_timestamp",
            side_effect=lambda: next(timestamps),
        ):
            first = self.client.post(
                f"/api/issues/{issue.id}/snippets",
                json=self.snippet_payload(filename="first.py"),
            )
            second = self.client.post(
                f"/api/issues/{issue.id}/snippets",
                json=self.snippet_payload(filename="second.py"),
            )

        response = self.client.get(f"/api/issues/{issue.id}/snippets")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            [snippet["id"] for snippet in response.json()["snippets"]],
            [first.json()["id"], second.json()["id"]],
        )

    def test_empty_snippet_list(self):
        issue = self.create_issue()

        response = self.client.get(f"/api/issues/{issue.id}/snippets")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"snippets": []})

    def test_nonexistent_issue_returns_404(self):
        create_response = self.client.post(
            "/api/issues/not-an-issue/snippets",
            json=self.snippet_payload(),
        )
        list_response = self.client.get(
            "/api/issues/not-an-issue/snippets"
        )

        self.assertEqual(create_response.status_code, 404)
        self.assertEqual(list_response.status_code, 404)

    def test_snippets_are_separated_by_issue(self):
        first_issue = self.create_issue("Issue one")
        second_issue = self.create_issue("Issue two")
        created = self.client.post(
            f"/api/issues/{first_issue.id}/snippets",
            json=self.snippet_payload(),
        )

        first_results = self.client.get(
            f"/api/issues/{first_issue.id}/snippets"
        ).json()["snippets"]
        second_results = self.client.get(
            f"/api/issues/{second_issue.id}/snippets"
        ).json()["snippets"]

        self.assertEqual(len(first_results), 1)
        self.assertEqual(first_results[0]["id"], created.json()["id"])
        self.assertEqual(second_results, [])

    def test_snippets_persist_across_store_instances(self):
        issue = self.create_issue()
        response = self.client.post(
            f"/api/issues/{issue.id}/snippets",
            json=self.snippet_payload(),
        )
        new_store = CodeSnippetStore(self.database_path)

        snippets = new_store.list_snippets(issue.id)

        self.assertEqual([snippet.id for snippet in snippets], [response.json()["id"]])

    def test_database_initialization_preserves_issues_and_comments(self):
        issue = self.create_issue("Keep this issue")
        comment = self.issue_store.add_comment(
            issue.id,
            "Keep this comment",
            author="Member 4",
        )

        initialize_database(self.database_path)
        CodeSnippetStore(self.database_path)

        self.assertEqual(self.issue_store.get_issue(issue.id).id, issue.id)
        comments = self.issue_store.list_comments(issue.id)
        self.assertEqual([item.id for item in comments], [comment.id])

    def test_repeated_database_initialization_is_safe(self):
        issue = self.create_issue()
        first_store = CodeSnippetStore(self.database_path)
        first_snippet = first_store.create_snippet(
            issue_id=issue.id,
            author="Member 5",
            language="python",
            filename="safe.py",
            content="x = 1\n",
        )

        for _ in range(3):
            initialize_database(self.database_path)

        refreshed_store = CodeSnippetStore(self.database_path)
        snippets = refreshed_store.list_snippets(issue.id)

        self.assertEqual([snippet.id for snippet in snippets], [first_snippet.id])

    def test_invalid_and_oversized_submissions_are_rejected(self):
        issue = self.create_issue()
        payloads = (
            self.snippet_payload(author=" "),
            self.snippet_payload(language="\n"),
            self.snippet_payload(filename=" "),
            self.snippet_payload(content=" \t\n"),
            self.snippet_payload(author="a" * 101),
            self.snippet_payload(language="l" * 51),
            self.snippet_payload(filename="f" * 256),
            self.snippet_payload(content="x" * 20001),
        )

        for payload in payloads:
            with self.subTest(field=next(
                (key for key, value in payload.items()
                 if len(value) > {"author": 100, "language": 50,
                                  "filename": 255, "content": 20000}.get(
                                      key, 100000)),
                "blank",
            )):
                response = self.client.post(
                    f"/api/issues/{issue.id}/snippets",
                    json=payload,
                )
                self.assertEqual(response.status_code, 422)

    def test_unsafe_filenames_are_rejected(self):
        issue = self.create_issue()
        unsafe_filenames = (
            "/etc/passwd",
            "C:\\Users\\member\\code.py",
            "\\\\server\\share\\code.py",
            "//server/share/code.py",
            "../outside.py",
            "src/../../outside.py",
        )

        for filename in unsafe_filenames:
            with self.subTest(filename="unsafe path"):
                response = self.client.post(
                    f"/api/issues/{issue.id}/snippets",
                    json=self.snippet_payload(filename=filename),
                )
                self.assertEqual(response.status_code, 422)

    def test_credentials_and_sensitive_paths_are_rejected_without_leaking(self):
        issue = self.create_issue()
        sensitive_contents = (
            'API_KEY = "sk-ant-this-is-a-recognizable-secret-value"',
            "-----BEGIN PRIVATE KEY-----\nprivate-value\n-----END PRIVATE KEY-----",
            'config = "C:\\Users\\member\\secret.txt"',
            'config = "/home/member/private.txt"',
        )

        for sensitive_content in sensitive_contents:
            with self.subTest(kind="sensitive submission"):
                response = self.client.post(
                    f"/api/issues/{issue.id}/snippets",
                    json=self.snippet_payload(content=sensitive_content),
                )
                self.assertEqual(response.status_code, 422)
                self.assertNotIn(sensitive_content, response.text)
                self.assertNotIn("sk-ant-this-is-a-recognizable-secret-value",
                                 response.text)
                self.assertNotIn("private-value", response.text)

    def test_ids_and_timestamps_have_expected_formats(self):
        issue = self.create_issue()

        response = self.client.post(
            f"/api/issues/{issue.id}/snippets",
            json=self.snippet_payload(),
        )
        body = response.json()

        self.assertEqual(response.status_code, 201)
        self.assertRegex(body["id"], r"^[0-9a-f]{8}-[0-9a-f]{4}-[1-8][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$")
        self.assertRegex(body["created_at"], r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")

    def test_pagination_is_bounded_and_applied(self):
        issue = self.create_issue()
        for index in range(3):
            response = self.client.post(
                f"/api/issues/{issue.id}/snippets",
                json=self.snippet_payload(filename=f"file-{index}.py"),
            )
            self.assertEqual(response.status_code, 201)

        page = self.client.get(
            f"/api/issues/{issue.id}/snippets?limit=1&offset=1"
        )
        excessive_limit = self.client.get(
            f"/api/issues/{issue.id}/snippets?limit=101"
        )
        excessive_offset = self.client.get(
            f"/api/issues/{issue.id}/snippets?offset=1000001"
        )

        self.assertEqual(page.status_code, 200)
        self.assertEqual(len(page.json()["snippets"]), 1)
        self.assertEqual(excessive_limit.status_code, 422)
        self.assertEqual(excessive_offset.status_code, 422)

    def test_python_indentation_and_newlines_are_preserved(self):
        issue = self.create_issue()
        code = "def train():\r\n    if ready:\r\n        return model.fit(X, y)\r\n"

        created = self.client.post(
            f"/api/issues/{issue.id}/snippets",
            json=self.snippet_payload(content=code),
        )
        retrieved = self.client.get(
            f"/api/issues/{issue.id}/snippets"
        ).json()["snippets"][0]

        self.assertEqual(created.status_code, 201)
        self.assertEqual(created.json()["content"], code)
        self.assertEqual(retrieved["content"], code)

    def test_submitted_code_is_never_executed(self):
        issue = self.create_issue()
        marker_name = f"snippet-execution-{uuid.uuid4().hex}.tmp"
        marker_path = Path.cwd() / marker_name
        code = (
            "from pathlib import Path\n"
            f"Path({marker_name!r}).write_text('executed')\n"
        )

        try:
            response = self.client.post(
                f"/api/issues/{issue.id}/snippets",
                json=self.snippet_payload(content=code),
            )
            self.assertEqual(response.status_code, 201)
            self.assertEqual(response.json()["content"], code)
            self.assertFalse(marker_path.exists())
        finally:
            if marker_path.exists():
                marker_path.unlink()


if __name__ == "__main__":
    unittest.main()
