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
from backend.app.debugging.routes import get_issue_store, router


class CommentRouteTests(unittest.TestCase):
    def setUp(self):
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.database_path = Path(self.temporary_directory.name) / "comments.sqlite3"
        self.store = IssueStore(self.database_path)
        self.app = FastAPI()
        self.app.include_router(router)
        self.app.dependency_overrides[get_issue_store] = lambda: self.store
        self.client = TestClient(self.app)

    def tearDown(self):
        self.client.close()
        self.temporary_directory.cleanup()

    def create_issue(self, title="Comment test issue"):
        return self.store.create_issue(
            title=title,
            description=f"Test issue: {title}",
        )

    @staticmethod
    def comment_payload(**overrides):
        payload = {
            "author": "Member 5",
            "body": "I reproduced the issue.",
        }
        payload.update(overrides)
        return payload

    def test_successful_comment_creation(self):
        issue = self.create_issue()

        response = self.client.post(
            f"/api/issues/{issue.id}/comments",
            json=self.comment_payload(),
        )

        self.assertEqual(response.status_code, 201)
        comment = response.json()
        self.assertEqual(comment["issue_id"], issue.id)
        self.assertEqual(comment["author"], "Member 5")
        self.assertEqual(comment["body"], "I reproduced the issue.")
        self.assertEqual(comment["created_at"], comment["updated_at"])

    def test_multiple_comments_are_retrieved_chronologically(self):
        issue = self.create_issue()
        timestamps = iter((
            "2026-01-01T00:00:01Z",
            "2026-01-01T00:00:02Z",
        ))

        with patch(
            "backend.app.debugging.issue_store.utc_timestamp",
            side_effect=lambda: next(timestamps),
        ):
            first = self.client.post(
                f"/api/issues/{issue.id}/comments",
                json=self.comment_payload(body="First"),
            )
            second = self.client.post(
                f"/api/issues/{issue.id}/comments",
                json=self.comment_payload(body="Second"),
            )

        response = self.client.get(f"/api/issues/{issue.id}/comments")

        self.assertEqual(response.status_code, 200)
        comments = response.json()["comments"]
        self.assertEqual([item["id"] for item in comments], [
            first.json()["id"],
            second.json()["id"],
        ])

    def test_empty_comment_list_for_existing_issue(self):
        issue = self.create_issue()

        response = self.client.get(f"/api/issues/{issue.id}/comments")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"comments": []})

    def test_unknown_issue_returns_404_for_create_and_list(self):
        create_response = self.client.post(
            "/api/issues/not-an-issue/comments",
            json=self.comment_payload(),
        )
        list_response = self.client.get(
            "/api/issues/not-an-issue/comments"
        )

        self.assertEqual(create_response.status_code, 404)
        self.assertEqual(list_response.status_code, 404)

    def test_comments_are_separated_by_issue(self):
        first_issue = self.create_issue("Issue one")
        second_issue = self.create_issue("Issue two")
        created = self.client.post(
            f"/api/issues/{first_issue.id}/comments",
            json=self.comment_payload(body="Only for the first issue"),
        )

        first_comments = self.client.get(
            f"/api/issues/{first_issue.id}/comments"
        ).json()["comments"]
        second_comments = self.client.get(
            f"/api/issues/{second_issue.id}/comments"
        ).json()["comments"]

        self.assertEqual([item["id"] for item in first_comments], [
            created.json()["id"],
        ])
        self.assertEqual(second_comments, [])

    def test_comment_persists_across_store_instances(self):
        issue = self.create_issue()
        created = self.client.post(
            f"/api/issues/{issue.id}/comments",
            json=self.comment_payload(),
        )
        reopened_store = IssueStore(self.database_path)

        comments = reopened_store.list_comments(issue.id)

        self.assertEqual([comment.id for comment in comments], [
            created.json()["id"],
        ])

    def test_database_initialization_preserves_issues_comments_and_snippets(self):
        issue = self.create_issue("Preserved issue")
        comment = self.store.add_comment(
            issue.id,
            "Existing comment",
            author="Member 4",
        )
        snippet_store = CodeSnippetStore(self.database_path)
        snippet = snippet_store.create_snippet(
            issue_id=issue.id,
            author="Member 5",
            language="python",
            filename="src/model.py",
            content="model.fit(X, y)\n",
        )

        initialize_database(self.database_path)

        self.assertEqual(self.store.get_issue(issue.id).id, issue.id)
        self.assertEqual(
            [saved.id for saved in self.store.list_comments(issue.id)],
            [comment.id],
        )
        saved_snippets = CodeSnippetStore(self.database_path).list_snippets(issue.id)
        self.assertEqual([saved.id for saved in saved_snippets], [snippet.id])

    def test_repeated_database_initialization_is_safe(self):
        issue = self.create_issue()
        created = self.client.post(
            f"/api/issues/{issue.id}/comments",
            json=self.comment_payload(),
        )

        for _ in range(3):
            initialize_database(self.database_path)

        self.assertEqual(
            [comment.id for comment in self.store.list_comments(issue.id)],
            [created.json()["id"]],
        )

    def test_empty_and_whitespace_only_submissions_are_rejected(self):
        issue = self.create_issue()

        for payload in (
            self.comment_payload(body=""),
            self.comment_payload(body=" \t\r\n "),
            self.comment_payload(author=""),
            self.comment_payload(author=" \t "),
        ):
            with self.subTest(field="empty or whitespace"):
                response = self.client.post(
                    f"/api/issues/{issue.id}/comments",
                    json=payload,
                )
                self.assertEqual(response.status_code, 422)

    def test_author_and_body_maximum_lengths_are_accepted(self):
        issue = self.create_issue()
        author = "a" * 100
        body = "b" * 5000

        response = self.client.post(
            f"/api/issues/{issue.id}/comments",
            json=self.comment_payload(author=author, body=body),
        )

        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json()["author"], author)
        self.assertEqual(response.json()["body"], body)

    def test_oversized_author_and_body_are_rejected(self):
        issue = self.create_issue()

        for payload in (
            self.comment_payload(author="a" * 101),
            self.comment_payload(body="b" * 5001),
        ):
            with self.subTest(field="oversized"):
                response = self.client.post(
                    f"/api/issues/{issue.id}/comments",
                    json=payload,
                )
                self.assertEqual(response.status_code, 422)

    def test_store_validates_limits_for_non_route_callers(self):
        issue = self.create_issue()

        with self.assertRaises(ValueError):
            self.store.add_comment(issue.id, "valid body", author="a" * 101)
        with self.assertRaises(ValueError):
            self.store.add_comment(issue.id, "b" * 5001, author="Member 5")
        with self.assertRaises(ValueError):
            self.store.add_comment(issue.id, "valid body", author=" \t")

    def test_credentials_are_rejected_without_leaking_values(self):
        issue = self.create_issue()
        secret = "sk-ant-comment-example-sensitive-value"

        response = self.client.post(
            f"/api/issues/{issue.id}/comments",
            json=self.comment_payload(body=f'API_KEY = "{secret}"'),
        )

        self.assertEqual(response.status_code, 422)
        self.assertNotIn(secret, response.text)

    def test_sensitive_absolute_paths_are_rejected_without_leaking_values(self):
        issue = self.create_issue()
        sensitive_bodies = (
            r"File is at C:\Users\private\project.py",
            "File is at /home/member/private/project.py",
            "Network location is \\\\server\\share\\code.py",
        )

        for body in sensitive_bodies:
            with self.subTest(kind="absolute path"):
                response = self.client.post(
                    f"/api/issues/{issue.id}/comments",
                    json=self.comment_payload(body=body),
                )
                self.assertEqual(response.status_code, 422)
                self.assertNotIn(body, response.text)

    def test_private_key_is_rejected_without_leaking_value(self):
        issue = self.create_issue()
        private_value = "private-material-that-must-not-be-returned"
        body = (
            "-----BEGIN PRIVATE KEY-----\n"
            f"{private_value}\n"
            "-----END PRIVATE KEY-----"
        )

        response = self.client.post(
            f"/api/issues/{issue.id}/comments",
            json=self.comment_payload(body=body),
        )

        self.assertEqual(response.status_code, 422)
        self.assertNotIn(private_value, response.text)

    def test_uuid_and_utc_timestamps_are_returned(self):
        issue = self.create_issue()

        response = self.client.post(
            f"/api/issues/{issue.id}/comments",
            json=self.comment_payload(),
        )
        comment = response.json()

        self.assertEqual(response.status_code, 201)
        self.assertRegex(
            comment["id"],
            r"^[0-9a-f]{8}-[0-9a-f]{4}-[1-8][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$",
        )
        timestamp_pattern = r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$"
        self.assertRegex(comment["created_at"], timestamp_pattern)
        self.assertRegex(comment["updated_at"], timestamp_pattern)

    def test_pagination_and_invalid_pagination(self):
        issue = self.create_issue()
        for index in range(3):
            response = self.client.post(
                f"/api/issues/{issue.id}/comments",
                json=self.comment_payload(body=f"Comment {index}"),
            )
            self.assertEqual(response.status_code, 201)

        page = self.client.get(
            f"/api/issues/{issue.id}/comments?limit=1&offset=1"
        )
        zero_limit = self.client.get(
            f"/api/issues/{issue.id}/comments?limit=0"
        )
        excessive_limit = self.client.get(
            f"/api/issues/{issue.id}/comments?limit=101"
        )
        excessive_offset = self.client.get(
            f"/api/issues/{issue.id}/comments?offset=1000001"
        )

        self.assertEqual(page.status_code, 200)
        self.assertEqual(len(page.json()["comments"]), 1)
        self.assertEqual(zero_limit.status_code, 422)
        self.assertEqual(excessive_limit.status_code, 422)
        self.assertEqual(excessive_offset.status_code, 422)

    def test_same_timestamp_results_have_deterministic_id_order(self):
        issue = self.create_issue()
        same_time = "2026-01-01T00:00:00Z"

        with patch(
            "backend.app.debugging.issue_store.utc_timestamp",
            return_value=same_time,
        ):
            first = self.client.post(
                f"/api/issues/{issue.id}/comments",
                json=self.comment_payload(body="First inserted"),
            )
            second = self.client.post(
                f"/api/issues/{issue.id}/comments",
                json=self.comment_payload(body="Second inserted"),
            )

        comments = self.client.get(
            f"/api/issues/{issue.id}/comments"
        ).json()["comments"]

        self.assertEqual(
            [comment["id"] for comment in comments],
            sorted((first.json()["id"], second.json()["id"])),
        )

    def test_multiline_comment_formatting_is_preserved(self):
        issue = self.create_issue()
        body = "First line\r\n  Indented line\n\nFinal line "

        response = self.client.post(
            f"/api/issues/{issue.id}/comments",
            json=self.comment_payload(body=body),
        )
        retrieved = self.client.get(
            f"/api/issues/{issue.id}/comments"
        ).json()["comments"][0]

        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json()["body"], body)
        self.assertEqual(retrieved["body"], body)

    def test_comment_is_plain_text_and_never_executed(self):
        issue = self.create_issue()
        marker_name = f"comment-execution-{uuid.uuid4().hex}.tmp"
        marker_path = Path.cwd() / marker_name
        body = (
            "<script>alert('literal text')</script>\n"
            "from pathlib import Path\n"
            f"Path({marker_name!r}).write_text('executed')\n"
        )

        try:
            created = self.client.post(
                f"/api/issues/{issue.id}/comments",
                json=self.comment_payload(body=body),
            )
            retrieved = self.client.get(
                f"/api/issues/{issue.id}/comments"
            ).json()["comments"][0]

            self.assertEqual(created.status_code, 201)
            self.assertEqual(created.json()["body"], body)
            self.assertEqual(retrieved["body"], body)
            self.assertFalse(marker_path.exists())
        finally:
            if marker_path.exists():
                marker_path.unlink()


if __name__ == "__main__":
    unittest.main()
