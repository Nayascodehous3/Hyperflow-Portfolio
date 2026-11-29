import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from backend.app.debugging.runtime_analyzer import execute_file

REPOSITORY_ROOT = Path(__file__).resolve().parents[1]


class RuntimeAnalyzerTests(unittest.TestCase):
    def test_successful_demo_script(self):
        result = execute_file(
            "demo_fixtures/sample_debug_clean.py",
            workspace_root=REPOSITORY_ROOT,
        )

        self.assertTrue(result["success"])
        self.assertEqual(result["category"], "execution_completed")
        self.assertEqual(result["file"], "demo_fixtures/sample_debug_clean.py")
        self.assertIn("0.85", result["stdout"])
        self.assertEqual(result["issues"], [])

    def test_python_name_error_is_captured(self):
        result = execute_file(
            "demo_fixtures/sample_debug_error.py",
            workspace_root=REPOSITORY_ROOT,
        )

        self.assertTrue(result["success"])
        self.assertEqual(result["category"], "runtime_error")
        issue = result["issues"][0]
        self.assertEqual(issue["type"], "runtime_error")
        self.assertEqual(issue["code"], "NameError")
        self.assertIn("correct_predictions", issue["message"])
        self.assertEqual(issue["file"], "demo_fixtures/sample_debug_error.py")
        self.assertEqual(issue["line"], 4)
        self.assertEqual(issue["column"], None)

    def test_invalid_machine_learning_parameter_is_captured(self):
        result = execute_file(
            "demo_fixtures/qda/07_horrible_qda.py",
            arguments=["--failure", "reg-param"],
            workspace_root=REPOSITORY_ROOT,
        )

        self.assertTrue(result["success"])
        self.assertEqual(result["category"], "runtime_error")
        issue = result["issues"][0]
        self.assertTrue(
            issue["code"].endswith("InvalidParameterError")
            or issue["code"].endswith("ValueError")
            or issue["code"].endswith("RuntimeError")
        )
        self.assertIn("0", issue["message"] + " " + result["traceback"])

    def test_execution_timeout_is_distinguished(self):
        with patch(
            "backend.app.debugging.runtime_analyzer.subprocess.run",
            side_effect=subprocess.TimeoutExpired("python", 1),
        ):
            result = execute_file(
                "demo_fixtures/sample_debug_clean.py",
                workspace_root=REPOSITORY_ROOT,
                timeout_seconds=1,
            )

        self.assertFalse(result["success"])
        self.assertEqual(result["category"], "execution_timeout")

    def test_missing_file_is_rejected(self):
        result = execute_file(
            "demo_fixtures/does_not_exist.py",
            workspace_root=REPOSITORY_ROOT,
        )

        self.assertFalse(result["success"])
        self.assertEqual(result["category"], "missing_file")

    def test_unapproved_script_is_rejected(self):
        with tempfile.NamedTemporaryFile(
            suffix=".py",
            dir=REPOSITORY_ROOT,
            delete=False,
        ) as script:
            script.write(b"print('not approved')\n")
            script_path = Path(script.name)

        try:
            relative_path = script_path.relative_to(REPOSITORY_ROOT)
            result = execute_file(
                relative_path,
                workspace_root=REPOSITORY_ROOT,
            )
        finally:
            script_path.unlink(missing_ok=True)

        self.assertFalse(result["success"])
        self.assertEqual(result["category"], "untrusted_script")
        self.assertEqual(result["file"], relative_path.as_posix())

    def test_directory_traversal_is_rejected(self):
        outside_file = Path(tempfile.gettempdir()) / "runtime_outside.py"
        outside_file.write_text("print('outside')\n", encoding="utf-8")
        try:
            result = execute_file(
                outside_file,
                workspace_root=REPOSITORY_ROOT,
            )
        finally:
            outside_file.unlink(missing_ok=True)

        self.assertFalse(result["success"])
        self.assertEqual(result["category"], "outside_workspace")

    def test_symbolic_link_escape_is_rejected(self):
        outside_file = Path(tempfile.gettempdir()) / "runtime_link_target.py"
        outside_file.write_text("print('outside')\n", encoding="utf-8")
        link_path = REPOSITORY_ROOT / "demo_fixtures" / "_runtime_test_link.py"
        try:
            link_path.unlink(missing_ok=True)
            link_path.symlink_to(outside_file)
            result = execute_file(
                link_path,
                workspace_root=REPOSITORY_ROOT,
            )
        except OSError:
            self.skipTest("Symbolic links are not available in this environment")
        finally:
            link_path.unlink(missing_ok=True)
            outside_file.unlink(missing_ok=True)

        self.assertFalse(result["success"])
        self.assertEqual(result["category"], "outside_workspace")

    def test_workspace_paths_and_secret_values_are_redacted(self):
        with patch(
            "backend.app.debugging.runtime_analyzer.subprocess.run",
        ) as mock_run:
            mock_run.return_value.returncode = 1
            mock_run.return_value.stdout = ""
            mock_run.return_value.stderr = (
                'Traceback (most recent call last):\n'
                f'  File "{REPOSITORY_ROOT}/demo_fixtures/sample_debug_error.py", '
                'line 4, in calculate_accuracy\n'
                'NameError: token=super-secret\n'
            )
            result = execute_file(
                "demo_fixtures/sample_debug_error.py",
                workspace_root=REPOSITORY_ROOT,
            )

        self.assertTrue(result["success"])
        self.assertNotIn(str(REPOSITORY_ROOT), result["traceback"])
        self.assertNotIn("super-secret", result["traceback"])
        self.assertEqual(
            result["traceback"].count("<redacted>"),
            1,
        )

    def test_cli_exit_codes(self):
        script = REPOSITORY_ROOT / "backend/app/debugging/runtime_analyzer.py"

        runtime_issue = subprocess.run(
            [sys.executable, str(script), "demo_fixtures/sample_debug_error.py"],
            cwd=REPOSITORY_ROOT,
            capture_output=True,
            text=True,
            check=False,
        )
        missing_file = subprocess.run(
            [sys.executable, str(script), "demo_fixtures/does_not_exist.py"],
            cwd=REPOSITORY_ROOT,
            capture_output=True,
            text=True,
            check=False,
        )

        self.assertEqual(runtime_issue.returncode, 0)
        self.assertEqual(missing_file.returncode, 1)


if __name__ == "__main__":
    unittest.main()
