import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from backend.app.debugging.static_analyzer import analyze_file

REPOSITORY_ROOT = Path(__file__).resolve().parents[1]


class StaticAnalyzerTests(unittest.TestCase):
    def test_clean_fixture_has_no_issues_and_completed_successfully(self):
        result = analyze_file(
            "demo_fixtures/sample_debug_clean.py",
            workspace_root=REPOSITORY_ROOT,
        )

        self.assertTrue(result["success"])
        self.assertEqual(result["category"], "analysis_completed")
        self.assertEqual(result["file"], "demo_fixtures/sample_debug_clean.py")
        self.assertEqual(result["total_issues"], 0)
        self.assertEqual(result["issues"], [])

    def test_error_fixture_reports_real_ruff_findings(self):
        result = analyze_file(
            "demo_fixtures/sample_debug_error.py",
            workspace_root=REPOSITORY_ROOT,
        )

        self.assertTrue(result["success"])
        self.assertEqual(result["category"], "coding_issues_found")
        self.assertGreater(result["total_issues"], 0)
        codes = {issue["code"] for issue in result["issues"]}
        self.assertIn("F821", codes)
        self.assertIn("F401", codes)
        self.assertTrue(
            all(issue["file"] == "demo_fixtures/sample_debug_error.py"
                for issue in result["issues"])
        )

    def test_missing_file_is_not_successful_and_has_relative_details(self):
        result = analyze_file(
            "demo_fixtures/does_not_exist.py",
            workspace_root=REPOSITORY_ROOT,
        )

        self.assertFalse(result["success"])
        self.assertEqual(result["category"], "missing_file")
        self.assertEqual(result["issues"], [])

    def test_directory_traversal_is_rejected(self):
        outside_file = Path(tempfile.gettempdir()) / "hyperflow_outside.py"
        outside_file.write_text("print('outside')\n", encoding="utf-8")
        try:
            result = analyze_file(
                outside_file,
                workspace_root=REPOSITORY_ROOT,
            )
        finally:
            outside_file.unlink(missing_ok=True)

        self.assertFalse(result["success"])
        self.assertEqual(result["category"], "outside_workspace")

    def test_symbolic_link_escape_is_rejected(self):
        outside_file = Path(tempfile.gettempdir()) / "hyperflow_link_target.py"
        outside_file.write_text("print('outside')\n", encoding="utf-8")
        link_path = REPOSITORY_ROOT / "demo_fixtures" / "_hyperflow_test_link.py"
        try:
            link_path.unlink(missing_ok=True)
            link_path.symlink_to(outside_file)
            result = analyze_file(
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

    def test_file_size_limit_is_enforced(self):
        with tempfile.NamedTemporaryFile(
            suffix=".py",
            dir=REPOSITORY_ROOT,
            delete=False,
        ) as large_file:
            large_file.write(b"x = 1\n" * 100)
            large_file_path = Path(large_file.name)

        try:
            relative_path = large_file_path.relative_to(REPOSITORY_ROOT)
            result = analyze_file(
                relative_path,
                workspace_root=REPOSITORY_ROOT,
                max_file_size_bytes=10,
            )
        finally:
            large_file_path.unlink(missing_ok=True)

        self.assertFalse(result["success"])
        self.assertEqual(result["category"], "file_too_large")
        self.assertEqual(result["max_file_size_bytes"], 10)

    @patch("backend.app.debugging.static_analyzer.subprocess.run")
    def test_missing_ruff_dependency_is_distinguished(self, mock_run):
        mock_run.return_value.returncode = 1
        mock_run.return_value.stdout = ""
        mock_run.return_value.stderr = "No module named ruff"

        result = analyze_file(
            "demo_fixtures/sample_debug_clean.py",
            workspace_root=REPOSITORY_ROOT,
        )

        self.assertFalse(result["success"])
        self.assertEqual(result["category"], "missing_ruff_dependency")

    @patch("backend.app.debugging.static_analyzer.subprocess.run")
    def test_configuration_failure_is_distinguished(self, mock_run):
        mock_run.return_value.returncode = 2
        mock_run.return_value.stdout = ""
        mock_run.return_value.stderr = "Failed to parse Ruff configuration"

        result = analyze_file(
            "demo_fixtures/sample_debug_clean.py",
            workspace_root=REPOSITORY_ROOT,
        )

        self.assertFalse(result["success"])
        self.assertEqual(result["category"], "ruff_configuration_error")

    @patch(
        "backend.app.debugging.static_analyzer.subprocess.run",
        side_effect=subprocess.TimeoutExpired("ruff", 30),
    )
    def test_timeout_is_distinguished(self, mock_run):
        result = analyze_file(
            "demo_fixtures/sample_debug_clean.py",
            workspace_root=REPOSITORY_ROOT,
            timeout_seconds=30,
        )

        self.assertFalse(result["success"])
        self.assertEqual(result["category"], "analysis_timeout")

    @patch("backend.app.debugging.static_analyzer.subprocess.run")
    def test_diagnostic_details_are_preserved_without_severity(self, mock_run):
        mock_run.return_value.returncode = 1
        mock_run.return_value.stderr = ""
        mock_run.return_value.stdout = (
            '[{"code":"F401","message":"unused import","filename":"demo_fixtures/'
            'sample_debug_clean.py","location":{"row":1,"column":8},'
            '"end_location":{"row":1,"column":12},"fix":{"applicability":"safe",'
            '"edits":[]},"url":"https://docs.astral.sh/ruff/rules/unused-import/"}]'
        )

        result = analyze_file(
            "demo_fixtures/sample_debug_clean.py",
            workspace_root=REPOSITORY_ROOT,
        )

        issue = result["issues"][0]
        self.assertTrue(result["success"])
        self.assertEqual(issue["line"], 1)
        self.assertEqual(issue["end_line"], 1)
        self.assertEqual(issue["fix"]["applicability"], "safe")
        self.assertEqual(
            issue["documentation_url"],
            "https://docs.astral.sh/ruff/rules/unused-import/",
        )
        self.assertNotIn("severity", issue)

    def test_cli_uses_zero_for_coding_issues_and_nonzero_for_failure(self):
        script = REPOSITORY_ROOT / "backend/app/debugging/static_analyzer.py"

        issue_run = subprocess.run(
            [
                sys.executable,
                str(script),
                "demo_fixtures/sample_debug_error.py",
            ],
            cwd=REPOSITORY_ROOT,
            capture_output=True,
            check=False,
            text=True,
        )
        missing_run = subprocess.run(
            [
                sys.executable,
                str(script),
                "demo_fixtures/does_not_exist.py",
            ],
            cwd=REPOSITORY_ROOT,
            capture_output=True,
            check=False,
            text=True,
        )

        self.assertEqual(issue_run.returncode, 0)
        self.assertEqual(missing_run.returncode, 1)


if __name__ == "__main__":
    unittest.main()
