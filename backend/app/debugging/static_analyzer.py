
import json
import os
import subprocess
import sys
from pathlib import Path

DEFAULT_MAX_FILE_SIZE_BYTES = 1024 * 1024
DEFAULT_TIMEOUT_SECONDS = 30


def _failure(category: str, message: str, **details):
    return {
        "success": False,
        "category": category,
        "message": message,
        "issues": [],
        **details,
    }


def _approved_workspace(workspace_root: Path | None = None) -> Path:
    if workspace_root is not None:
        return Path(workspace_root).resolve()

    configured_root = os.getenv("HYPERFLOW_WORKSPACE_ROOT")
    if configured_root:
        return Path(configured_root).resolve()

    return Path(__file__).resolve().parents[3]


def _workspace_relative(resolved_path: Path, workspace: Path) -> str:
    return resolved_path.relative_to(workspace).as_posix()


def _positive_int(value: int | None, environment_name: str) -> int:
    if value is not None:
        if value <= 0:
            raise ValueError(f"{environment_name} must be a positive integer")
        return value

    configured_value = os.getenv(environment_name)
    if configured_value is None:
        return (
            DEFAULT_MAX_FILE_SIZE_BYTES
            if environment_name == "HYPERFLOW_MAX_FILE_SIZE_BYTES"
            else DEFAULT_TIMEOUT_SECONDS
        )

    try:
        parsed_value = int(configured_value)
    except ValueError as error:
        raise ValueError(
            f"{environment_name} must be a positive integer"
        ) from error

    if parsed_value <= 0:
        raise ValueError(f"{environment_name} must be a positive integer")
    return parsed_value


def analyze_file(
    file_path,
    workspace_root: Path | None = None,
    max_file_size_bytes: int | None = None,
    timeout_seconds: int | None = None,
):
    """Analyze one Python file inside the approved HyperFlow workspace with Ruff."""

    try:
        workspace = _approved_workspace(workspace_root)
        size_limit = _positive_int(
            max_file_size_bytes,
            "HYPERFLOW_MAX_FILE_SIZE_BYTES",
        )
        timeout = _positive_int(timeout_seconds, "HYPERFLOW_ANALYSIS_TIMEOUT_SECONDS")
    except (OSError, RuntimeError, ValueError) as error:
        return _failure("configuration_error", str(error))

    if not workspace.is_dir():
        return _failure(
            "configuration_error",
            "The approved workspace directory does not exist.",
        )

    requested_path = Path(file_path)
    if not requested_path.is_absolute():
        requested_path = workspace / requested_path

    try:
        resolved_path = requested_path.resolve(strict=True)
    except FileNotFoundError:
        return _failure("missing_file", "File not found.")
    except (OSError, RuntimeError) as error:
        return _failure("path_error", str(error))

    try:
        relative_path = _workspace_relative(resolved_path, workspace)
    except ValueError:
        return _failure(
            "outside_workspace",
            "File is outside the approved workspace.",
        )

    if not resolved_path.is_file():
        return _failure(
            "missing_file",
            "File not found.",
            file=relative_path,
        )

    if resolved_path.suffix.lower() != ".py":
        return _failure(
            "unsupported_file_type",
            "Only Python files are supported.",
            file=relative_path,
        )

    try:
        file_size = resolved_path.stat().st_size
    except OSError as error:
        return _failure("path_error", str(error), file=relative_path)

    if file_size > size_limit:
        return _failure(
            "file_too_large",
            f"File exceeds the configured {size_limit}-byte analysis limit.",
            file=relative_path,
            max_file_size_bytes=size_limit,
            file_size_bytes=file_size,
        )

    try:
        result = subprocess.run(
            [
                sys.executable,
                "-m",
                "ruff",
                "check",
                "--no-cache",
                "--output-format",
                "json",
                "--",
                str(resolved_path),
            ],
            capture_output=True,
            check=False,
            text=True,
            encoding="utf-8",
            timeout=timeout,
            cwd=str(workspace),
        )
    except FileNotFoundError:
        return _failure(
            "missing_ruff_dependency",
            "The Python Ruff module could not be started.",
            file=relative_path,
        )
    except subprocess.TimeoutExpired:
        return _failure(
            "analysis_timeout",
            f"Ruff analysis exceeded the {timeout}-second timeout.",
            file=relative_path,
            timeout_seconds=timeout,
        )
    except OSError as error:
        return _failure(
            "ruff_execution_error",
            str(error),
            file=relative_path,
        )

    stderr = result.stderr.strip()
    if "No module named ruff" in stderr:
        return _failure(
            "missing_ruff_dependency",
            "Ruff is not installed for the configured Python interpreter.",
            file=relative_path,
        )

    if result.returncode == 2:
        return _failure(
            "ruff_configuration_error",
            stderr or "Ruff could not load its configuration or analyze the file.",
            file=relative_path,
            ruff_exit_code=result.returncode,
        )

    if result.returncode not in (0, 1):
        return _failure(
            "ruff_execution_error",
            stderr or "Ruff analysis failed.",
            file=relative_path,
            ruff_exit_code=result.returncode,
        )

    try:
        raw_issues = json.loads(result.stdout)
    except json.JSONDecodeError as error:
        return _failure(
            "ruff_output_error",
            f"Ruff returned invalid JSON: {error}",
            file=relative_path,
        )

    if not isinstance(raw_issues, list):
        return _failure(
            "ruff_output_error",
            "Ruff returned an unexpected JSON result.",
            file=relative_path,
        )

    issues = []
    for issue in raw_issues:
        location = issue.get("location") or {}
        end_location = issue.get("end_location") or {}
        issues.append({
            "type": "static_analysis",
            "code": issue.get("code"),
            "message": issue.get("message"),
            "file": relative_path,
            "line": location.get("row"),
            "column": location.get("column"),
            "end_line": end_location.get("row"),
            "end_column": end_location.get("column"),
            "fix": issue.get("fix"),
            "documentation_url": issue.get("url"),
            "status": "open",
        })

    return {
        "success": True,
        "category": "coding_issues_found" if issues else "analysis_completed",
        "file": relative_path,
        "total_issues": len(issues),
        "issues": issues,
    }


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print("Usage: python static_analyzer.py <file>")
        sys.exit(2)

    results = analyze_file(sys.argv[1])
    print(json.dumps(results, indent=4))
    sys.exit(0 if results["success"] else 1)
