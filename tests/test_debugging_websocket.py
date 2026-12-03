import asyncio
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient
from httpx import ASGITransport, AsyncClient
from starlette.websockets import WebSocketDisconnect

from backend.app.debugging.code_snippet_store import CodeSnippetStore
from backend.app.debugging.issue_store import IssueStore
from backend.app.debugging.routes import (
    get_code_snippet_store,
    get_issue_store,
    router,
    static_analysis_router,
)
from backend.app.debugging.websocket_manager import WebSocketConnectionManager

ALLOWED_ORIGIN = "http://localhost:3000"


class FakeWebSocket:
    def __init__(self, send_text):
        self._send_text = send_text

    async def accept(self):
        return None

    async def send_text(self, message):
        await self._send_text(message)


class DebuggingWebSocketTests(unittest.TestCase):
    def setUp(self):
        self.temporary_directory = tempfile.TemporaryDirectory()
        database_path = Path(self.temporary_directory.name) / "websocket.sqlite3"
        self.issue_store = IssueStore(database_path)
        self.snippet_store = CodeSnippetStore(database_path)
        self.manager = WebSocketConnectionManager(
            allowed_origins={ALLOWED_ORIGIN},
            max_connections=10,
            max_connections_per_issue=2,
            send_timeout=0.1,
        )
        self.app = FastAPI()
        self.app.include_router(router)
        self.app.include_router(static_analysis_router)
        self.app.state.issue_store_override = self.issue_store
        self.app.state.code_snippet_store_override = self.snippet_store
        self.app.state.websocket_manager = self.manager
        self.app.dependency_overrides[get_issue_store] = lambda: self.issue_store
        self.app.dependency_overrides[get_code_snippet_store] = (
            lambda: self.snippet_store
        )
        self.client = TestClient(self.app, raise_server_exceptions=True)
        self.client.__enter__()

    def tearDown(self):
        self.client.__exit__(None, None, None)
        self.temporary_directory.cleanup()

    def create_issue(self, title="WebSocket issue"):
        return self.issue_store.create_issue(
            title=title,
            description=f"Test issue: {title}",
        )

    @staticmethod
    def issue_payload(**overrides):
        payload = {
            "title": "New issue",
            "description": "A runtime failure",
            "diagnostic_type": "runtime_error",
            "diagnostic_code": "ValueError",
            "file": "demo_fixtures/sample_debug_error.py",
            "line": 8,
        }
        payload.update(overrides)
        return payload

    @staticmethod
    def comment_payload(**overrides):
        payload = {"author": "Member 5", "body": "Found the cause."}
        payload.update(overrides)
        return payload

    @staticmethod
    def snippet_payload(**overrides):
        payload = {
            "author": "Member 5",
            "language": "python",
            "filename": "src/train.py",
            "content": "model.fit(X, y)\n",
        }
        payload.update(overrides)
        return payload

    def issue_socket(self, issue_id):
        return self.client.websocket_connect(
            f"/api/issues/{issue_id}/ws",
            headers={"origin": ALLOWED_ORIGIN},
            timeout=0.25,
        )

    def issue_list_socket(self, **kwargs):
        return self.client.websocket_connect(
            "/api/issues/ws",
            headers=kwargs.pop("headers", {"origin": ALLOWED_ORIGIN}),
            timeout=0.25,
            **kwargs,
        )

    @staticmethod
    def receive_json_bounded(websocket, timeout=0.5):
        async def receive():
            return await asyncio.wait_for(
                websocket._send_rx.receive(),
                timeout=timeout,
            )

        message = websocket.portal.call(receive)
        if message["type"] == "websocket.close":
            raise WebSocketDisconnect(
                code=message.get("code", 1000),
                reason=message.get("reason", ""),
            )
        return json.loads(message["text"])

    def assert_no_event(self, websocket):
        async def receive():
            return await asyncio.wait_for(
                websocket._send_rx.receive(),
                timeout=0.05,
            )

        with self.assertRaises(TimeoutError):
            websocket.portal.call(receive)

    def test_two_clients_receive_the_same_issue_update(self):
        issue = self.create_issue()

        with self.issue_socket(issue.id) as first, self.issue_socket(
            issue.id
        ) as second:
            response = self.client.patch(
                f"/api/issues/{issue.id}",
                json={"status": "resolved"},
            )

            self.assertEqual(response.status_code, 200)
            first_event = self.receive_json_bounded(first)
            second_event = self.receive_json_bounded(second)

        self.assertEqual(first_event, second_event)
        self.assertEqual(first_event["type"], "issue.updated")
        self.assertEqual(first_event["data"]["status"], "resolved")

    def test_issue_subscriptions_do_not_receive_other_issue_events(self):
        first_issue = self.create_issue("Issue one")
        second_issue = self.create_issue("Issue two")

        with self.issue_socket(first_issue.id) as first, self.issue_socket(
            second_issue.id
        ) as second:
            response = self.client.post(
                f"/api/issues/{first_issue.id}/comments",
                json=self.comment_payload(),
            )

            self.assertEqual(response.status_code, 201)
            event = self.receive_json_bounded(first)
            self.assertEqual(event["type"], "comment.created")
            self.assert_no_event(second)

    def test_issue_list_channel_does_not_receive_comments_or_snippets(self):
        issue = self.create_issue()

        with self.issue_list_socket() as issue_list, self.issue_socket(
            issue.id
        ) as issue_socket:
            comment_response = self.client.post(
                f"/api/issues/{issue.id}/comments",
                json=self.comment_payload(),
            )
            snippet_response = self.client.post(
                f"/api/issues/{issue.id}/snippets",
                json=self.snippet_payload(),
            )

            self.assertEqual(comment_response.status_code, 201)
            self.assertEqual(snippet_response.status_code, 201)
            self.assertEqual(
                self.receive_json_bounded(issue_socket)["type"],
                "comment.created",
            )
            self.assertEqual(
                self.receive_json_bounded(issue_socket)["type"],
                "snippet.created",
            )
            self.assert_no_event(issue_list)

    def test_issue_list_receives_minimal_creation_and_update_events(self):
        with self.issue_list_socket() as websocket:
            created = self.client.post(
                "/api/issues",
                json=self.issue_payload(),
            )
            self.assertEqual(created.status_code, 201)
            create_event = self.receive_json_bounded(websocket)

            issue_id = created.json()["id"]
            updated = self.client.patch(
                f"/api/issues/{issue_id}",
                json={"status": "in_progress"},
            )
            self.assertEqual(updated.status_code, 200)
            update_event = self.receive_json_bounded(websocket)

        for event, expected_type in (
            (create_event, "issue.created"),
            (update_event, "issue.updated"),
        ):
            self.assertEqual(event["type"], expected_type)
            self.assertEqual(
                set(event["data"]),
                {"id", "status", "created_at", "updated_at"},
            )
            self.assertNotIn("description", event["data"])
            self.assertNotIn("traceback", event["data"])
            self.assertEqual(event["data"]["id"], issue_id)

    def test_issue_specific_update_event_uses_issue_response_shape(self):
        issue = self.create_issue()

        with self.issue_socket(issue.id) as issue_socket:
            response = self.client.patch(
                f"/api/issues/{issue.id}",
                json={"status": "in_progress"},
            )
            self.assertEqual(response.status_code, 200)
            event = self.receive_json_bounded(issue_socket)

        self.assertEqual(event["type"], "issue.updated")
        self.assertEqual(
            set(event["data"]),
            set(response.json()),
        )
        self.assertEqual(event["data"]["id"], issue.id)

    def test_issue_event_redacts_credentials_and_sensitive_paths(self):
        secrets = (
            "secret-title-value",
            "secret-description-value",
            "secret-url-value",
            "private-file.py",
        )
        issue = self.issue_store.create_issue(
            title="api_key=secret-title-value",
            description="password=secret-description-value",
            file=r"C:\Users\Private\private-file.py",
            documentation_url=(
                "https://docs.example.test/reference"
                "?api_key=secret-url-value"
            ),
        )

        with self.issue_socket(issue.id) as websocket:
            response = self.client.patch(
                f"/api/issues/{issue.id}",
                json={"status": "in_progress"},
            )
            self.assertEqual(response.status_code, 200)
            event = self.receive_json_bounded(websocket)

        serialized = json.dumps(event)
        for secret in secrets:
            self.assertNotIn(secret, serialized)
        self.assertIn("https://docs.example.test/reference", serialized)
        self.assertEqual(event["type"], "issue.updated")

    def test_comment_event_is_published_after_database_commit(self):
        issue = self.create_issue()

        with self.issue_socket(issue.id) as websocket:
            response = self.client.post(
                f"/api/issues/{issue.id}/comments",
                json=self.comment_payload(),
            )
            self.assertEqual(response.status_code, 201)
            event = self.receive_json_bounded(websocket)

        comment_id = response.json()["id"]
        persisted = self.issue_store.list_comments(issue.id)
        self.assertEqual(event["type"], "comment.created")
        self.assertEqual(event["data"], response.json())
        self.assertEqual([comment.id for comment in persisted], [comment_id])

    def test_snippet_event_is_published_after_database_commit(self):
        issue = self.create_issue()

        with self.issue_socket(issue.id) as websocket:
            response = self.client.post(
                f"/api/issues/{issue.id}/snippets",
                json=self.snippet_payload(),
            )
            self.assertEqual(response.status_code, 201)
            event = self.receive_json_bounded(websocket)

        persisted = self.snippet_store.list_snippets(issue.id)
        self.assertEqual(event["type"], "snippet.created")
        self.assertEqual(event["data"], response.json())
        self.assertEqual([item.id for item in persisted], [response.json()["id"]])

    def test_concurrent_duplicate_issue_requests_publish_only_once(self):
        payload = self.issue_payload(title="Concurrent duplicate")

        async def submit_concurrently():
            events = []

            async def record_event(issue_id, issue_event, *, issue_list_event=None):
                events.append((issue_id, issue_event, issue_list_event))

            with patch.object(self.manager, "broadcast", new=record_event):
                async with AsyncClient(
                    transport=ASGITransport(app=self.app),
                    base_url="http://testserver",
                ) as client:
                    responses = await asyncio.gather(
                        client.post("/api/issues", json=payload),
                        client.post("/api/issues", json=payload),
                    )
            return responses, events

        responses, events = asyncio.run(submit_concurrently())

        self.assertEqual([response.status_code for response in responses], [201, 201])
        self.assertEqual(
            len({response.json()["id"] for response in responses}),
            1,
        )
        self.assertEqual(len(self.issue_store.list_issues()), 1)
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0][1]["type"], "issue.created")

    def test_static_analysis_notifies_only_newly_persisted_issues(self):
        result = {
            "success": True,
            "category": "coding_issues_found",
            "file": "demo_fixtures/sample_debug_error.py",
            "total_issues": 1,
            "issues": [
                {
                    "type": "static_analysis",
                    "code": "F401",
                    "message": "unused import",
                    "file": "demo_fixtures/sample_debug_error.py",
                    "line": 1,
                    "column": 8,
                    "end_line": 1,
                    "end_column": 12,
                    "fix": {"applicability": "safe", "edits": []},
                    "documentation_url": (
                        "https://docs.astral.sh/ruff/rules/unused-import/"
                    ),
                    "status": "open",
                }
            ],
        }

        with self.issue_list_socket() as websocket:
            with patch(
                "backend.app.debugging.routes.analyze_file",
                return_value=result,
            ):
                created = self.client.post(
                    "/api/debugging/analyze/static",
                    json={"file": "demo_fixtures/sample_debug_error.py"},
                )
            self.assertEqual(created.status_code, 200)
            create_event = self.receive_json_bounded(websocket)
            issue_id = created.json()["issues"][0]["id"]
            self.assertIsNotNone(self.issue_store.get_issue(issue_id))

            with patch(
                "backend.app.debugging.routes.analyze_file",
                return_value=result,
            ):
                repeated = self.client.post(
                    "/api/debugging/analyze/static",
                    json={"file": "demo_fixtures/sample_debug_error.py"},
                )
            self.assertEqual(repeated.status_code, 200)
            self.assertEqual(repeated.json()["new_issue_count"], 0)
            self.assert_no_event(websocket)

        self.assertEqual(create_event["type"], "issue.created")
        self.assertEqual(
            set(create_event["data"]),
            {"id", "status", "created_at", "updated_at"},
        )
        self.assertEqual(create_event["data"]["id"], issue_id)
        self.assertEqual(len(self.issue_store.list_issues()), 1)

    def test_static_analysis_clean_or_failed_runs_do_not_publish_events(self):
        clean_result = {
            "success": True,
            "category": "analysis_completed",
            "file": "demo_fixtures/sample_debug_clean.py",
            "total_issues": 0,
            "issues": [],
        }
        failed_result = {
            "success": False,
            "category": "analysis_timeout",
            "message": "private subprocess detail",
            "issues": [],
        }

        with self.issue_list_socket() as websocket:
            with patch(
                "backend.app.debugging.routes.analyze_file",
                return_value=clean_result,
            ):
                clean_response = self.client.post(
                    "/api/debugging/analyze/static",
                    json={"file": "demo_fixtures/sample_debug_clean.py"},
                )
            self.assertEqual(clean_response.status_code, 200)
            self.assert_no_event(websocket)

            with patch(
                "backend.app.debugging.routes.analyze_file",
                return_value=failed_result,
            ):
                failed_response = self.client.post(
                    "/api/debugging/analyze/static",
                    json={"file": "demo_fixtures/sample_debug_error.py"},
                )
            self.assertEqual(failed_response.status_code, 504)
            self.assert_no_event(websocket)

        self.assertEqual(self.issue_store.list_issues(), [])

    def test_websocket_delivery_failure_does_not_undo_committed_analysis(self):
        result = {
            "success": True,
            "category": "coding_issues_found",
            "file": "demo_fixtures/sample_debug_error.py",
            "total_issues": 1,
            "issues": [
                {
                    "type": "static_analysis",
                    "code": "F401",
                    "message": "unused import",
                    "file": "demo_fixtures/sample_debug_error.py",
                    "line": 1,
                    "column": 8,
                    "end_line": 1,
                    "end_column": 12,
                    "fix": None,
                    "documentation_url": None,
                    "status": "open",
                }
            ],
        }
        with (
            patch(
                "backend.app.debugging.routes.analyze_file",
                return_value=result,
            ),
            patch.object(
                self.manager,
                "broadcast",
                side_effect=RuntimeError("controlled websocket failure"),
            ),
        ):
            response = self.client.post(
                "/api/debugging/analyze/static",
                json={"file": "demo_fixtures/sample_debug_error.py"},
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["new_issue_count"], 1)
        self.assertEqual(len(self.issue_store.list_issues()), 1)

    def test_static_analysis_database_failure_publishes_no_event(self):
        result = {
            "success": True,
            "category": "coding_issues_found",
            "file": "demo_fixtures/sample_debug_error.py",
            "total_issues": 1,
            "issues": [
                {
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
            ],
        }

        with self.issue_list_socket() as websocket:
            with (
                patch(
                    "backend.app.debugging.routes.analyze_file",
                    return_value=result,
                ),
                patch.object(
                    self.issue_store,
                    "create_from_static_analyzer_diagnostics",
                    side_effect=RuntimeError("controlled database failure"),
                ),
            ):
                response = self.client.post(
                    "/api/debugging/analyze/static",
                    json={"file": "demo_fixtures/sample_debug_error.py"},
                )
            self.assertEqual(response.status_code, 500)
            self.assert_no_event(websocket)

        self.assertEqual(self.issue_store.list_issues(), [])

    def test_duplicate_issue_store_result_preserves_existing_caller_behavior(self):
        diagnostic = {
            "type": "runtime_error",
            "code": "ValueError",
            "message": "A stable diagnostic",
            "file": "demo.py",
            "line": 3,
        }

        first = self.issue_store.create_from_diagnostic(diagnostic)
        second = self.issue_store.create_from_diagnostic(diagnostic)
        third, was_created = self.issue_store.create_from_diagnostic_with_status(
            diagnostic
        )

        self.assertEqual(first.id, second.id)
        self.assertEqual(first.id, third.id)
        self.assertFalse(was_created)

    def test_rejected_and_failed_requests_do_not_publish_events(self):
        issue = self.create_issue()

        with self.issue_socket(issue.id) as websocket:
            invalid = self.client.post(
                f"/api/issues/{issue.id}/comments",
                json=self.comment_payload(body=""),
            )
            self.assertEqual(invalid.status_code, 422)

            with patch.object(
                self.issue_store,
                "add_comment",
                side_effect=RuntimeError("database unavailable"),
            ):
                failed = self.client.post(
                    f"/api/issues/{issue.id}/comments",
                    json=self.comment_payload(),
                )
            self.assertEqual(failed.status_code, 500)
            self.assert_no_event(websocket)

    def test_unknown_issue_subscription_is_rejected(self):
        with self.assertRaises(WebSocketDisconnect), self.issue_socket(
            "not-an-issue"
        ):
            pass

    def test_origin_allowlist_and_missing_origin_policy(self):
        with self.assertRaises(WebSocketDisconnect), self.issue_list_socket(
            headers={"origin": "https://untrusted.example"}
        ):
            pass

        with self.assertRaises(WebSocketDisconnect), self.client.websocket_connect(
            "/api/issues/ws",
            timeout=0.25,
        ):
            pass

        with self.issue_list_socket():
            self.assertEqual(self.manager.connection_count, 1)

    def test_per_issue_connection_limit_is_enforced(self):
        issue = self.create_issue()
        self.manager = WebSocketConnectionManager(
            allowed_origins={ALLOWED_ORIGIN},
            max_connections=10,
            max_connections_per_issue=1,
        )
        self.app.state.websocket_manager = self.manager

        with self.issue_socket(issue.id):
            with self.assertRaises(WebSocketDisconnect), self.issue_socket(issue.id):
                pass
            self.assertEqual(self.manager.connection_count, 1)

    def test_global_connection_limit_is_enforced(self):
        issue = self.create_issue()
        self.manager = WebSocketConnectionManager(
            allowed_origins={ALLOWED_ORIGIN},
            max_connections=1,
            max_connections_per_issue=2,
        )
        self.app.state.websocket_manager = self.manager

        with self.issue_socket(issue.id):
            with self.assertRaises(WebSocketDisconnect), self.issue_list_socket():
                pass
            self.assertEqual(self.manager.connection_count, 1)

    def test_manager_limits_and_origins_are_environment_configurable(self):
        settings = {
            "HYPERFLOW_WS_ALLOWED_ORIGINS": "https://team.example",
            "HYPERFLOW_WS_ALLOW_MISSING_ORIGIN": "true",
            "HYPERFLOW_WS_MAX_CONNECTIONS": "7",
            "HYPERFLOW_WS_MAX_CONNECTIONS_PER_ISSUE": "3",
            "HYPERFLOW_WS_SEND_TIMEOUT_SECONDS": "0.75",
        }

        with patch.dict(os.environ, settings):
            manager = WebSocketConnectionManager.from_environment()

        self.assertEqual(manager.allowed_origins, {"https://team.example"})
        self.assertTrue(manager.is_origin_allowed(None))
        self.assertEqual(manager.max_connections, 7)
        self.assertEqual(manager.max_connections_per_issue, 3)
        self.assertEqual(manager.send_timeout, 0.75)

    def test_disconnected_clients_are_removed(self):
        issue = self.create_issue()

        with self.issue_socket(issue.id):
            self.assertEqual(self.manager.connection_count, 1)

        self.assertEqual(self.manager.connection_count, 0)
        self.assertNotIn(issue.id, self.manager._issue_subscribers)

    def test_websocket_rejects_client_messages(self):
        issue = self.create_issue()

        with self.issue_socket(issue.id) as websocket:
            websocket.send_json({"action": "create_issue"})
            with self.assertRaises(WebSocketDisconnect):
                self.receive_json_bounded(websocket)

        self.assertEqual(self.issue_store.get_issue(issue.id).title, issue.title)
        self.assertEqual(self.manager.connection_count, 0)

    def test_manager_removes_slow_client_without_blocking_healthy_client(self):
        async def run_test():
            manager = WebSocketConnectionManager(
                allowed_origins={ALLOWED_ORIGIN},
                send_timeout=0.02,
            )
            healthy_messages = []
            never = asyncio.Event()

            async def slow_send(_message):
                await never.wait()

            async def healthy_send(message):
                healthy_messages.append(message)

            await manager.connect(
                FakeWebSocket(slow_send),
                issue_id="issue-1",
            )
            await manager.connect(
                FakeWebSocket(healthy_send),
                issue_id="issue-1",
            )

            await manager.broadcast(
                "issue-1",
                {"type": "comment.created", "data": {"id": "comment-1"}},
            )

            self.assertEqual(manager.connection_count, 1)
            self.assertEqual(len(healthy_messages), 1)
            self.assertEqual(
                json.loads(healthy_messages[0])["type"],
                "comment.created",
            )

        asyncio.run(run_test())

    def test_manager_removes_broken_client_without_blocking_healthy_client(self):
        async def run_test():
            manager = WebSocketConnectionManager(
                allowed_origins={ALLOWED_ORIGIN},
            )
            healthy_messages = []

            async def broken_send(_message):
                raise RuntimeError("socket closed")

            async def healthy_send(message):
                healthy_messages.append(message)

            await manager.connect(
                FakeWebSocket(broken_send),
                issue_id="issue-1",
            )
            await manager.connect(
                FakeWebSocket(healthy_send),
                issue_id="issue-1",
            )

            await manager.broadcast(
                "issue-1",
                {"type": "issue.updated", "data": {"id": "issue-1"}},
            )

            self.assertEqual(manager.connection_count, 1)
            self.assertEqual(len(healthy_messages), 1)

        asyncio.run(run_test())

    def test_concurrent_publications_are_serialized_per_connection(self):
        async def run_test():
            manager = WebSocketConnectionManager(
                allowed_origins={ALLOWED_ORIGIN},
                send_timeout=0.2,
            )
            state = {"active": 0, "max_active": 0, "messages": []}

            async def capture_send(message):
                state["active"] += 1
                state["max_active"] = max(
                    state["max_active"],
                    state["active"],
                )
                await asyncio.sleep(0.01)
                state["messages"].append(message)
                state["active"] -= 1

            await manager.connect(
                FakeWebSocket(capture_send),
                issue_id="issue-1",
            )
            await asyncio.gather(
                manager.broadcast(
                    "issue-1",
                    {"type": "issue.created", "data": {"id": "issue-1"}},
                ),
                manager.broadcast(
                    "issue-1",
                    {"type": "issue.updated", "data": {"id": "issue-1"}},
                ),
            )

            self.assertEqual(state["max_active"], 1)
            decoded = [json.loads(message) for message in state["messages"]]
            self.assertEqual(
                {message["type"] for message in decoded},
                {"issue.created", "issue.updated"},
            )

        asyncio.run(run_test())


if __name__ == "__main__":
    unittest.main()
