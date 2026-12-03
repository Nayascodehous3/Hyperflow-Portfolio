import json
import os
import re
import subprocess
import sys
from pathlib import Path

DEFAULT_MAX_FILE_SIZE_BYTES = 1024 * 1024
DEFAULT_TIMEOUT_SECONDS = 30

APPROVED_DEMONSTRATION_SCRIPTS = frozenset({
    "demo_fixtures/sample_debug_clean.py",
    "demo_fixtures/sample_debug_error.py",
    "demo_fixtures/qda/01_perfect_qda.py",
    "demo_fixtures/qda/02_almost_perfect_qda.py",
    "demo_fixtures/qda/03_really_good_qda.py",
    "demo_fixtures/qda/04_good_qda.py",
    "demo_fixtures/qda/05_okay_qda.py",
    "demo_fixtures/qda/06_bad_qda.py",
    "demo_fixtures/qda/07_horrible_qda.py",
    "demo_fixtures/sgd/01_good_sgd.py",
    "demo_fixtures/sgd/02_perfect_sgd.py",
    "demo_fixtures/sgd/03_bad_sgd.py",
    "demo_fixtures/sgd/04_okay_sgd.py",
})


def _approved_workspace(workspace_root: Path | None = None) -> Path:
    if workspace_root is not None:
        return Path(workspace_root).resolve()

    configured_root = os.getenv("HYPERFLOW_WORKSPACE_ROOT")
    if configured_root:
        return Path(configured_root).resolve()

    return Path(__file__).resolve().parents[3]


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


def _failure(category: str, message: str, file: str | None = None, **details):
    response = {
        "success": False,
        "category": category,
        "message": message,
        "issues": [],
    }
    if file is not None:
        response["file"] = file
    response.update(details)
    return response


def _safe_environment() -> dict[str, str]:
    sensitive_names = (
        "KEY",
        "SECRET",
        "TOKEN",
        "PASSWORD",
        "PASSWD",
        "CREDENTIAL",
        "PRIVATE",
    )
    environment = {}
    for name, value in os.environ.items():
        if not any(marker in name.upper() for marker in sensitive_names):
            environment[name] = value
    environment["PYTHONNOUSERSITE"] = "1"
    return environment


def _sanitize_text(text: str, workspace: Path) -> str:
    sanitized = text
    workspace_text = str(workspace)
    sanitized = sanitized.replace(workspace_text, "<workspace>")

    secret_patterns = (
        (
            r"(?i)\b(?:api[_-]?key|authorization|password|passwd|secret|token)\b"
            r"(\s*[:=]\s*)([^\s,'\"]+)"
        ),
        r"(?i)(bearer\s+)[A-Za-z0-9._~+/=-]+",
    )
    for pattern in secret_patterns:
        if pattern.startswith("(?i)(bearer"):
            sanitized = re.sub(pattern, r"\1<redacted>", sanitized)
        else:
            sanitized = re.sub(pattern, r"\1<redacted>", sanitized)

    absolute_path_pattern = re.compile(
        r"(?<![\w>])(?:[A-Za-z]:[\\/][^\s:'\"),]+|"
        r"/(?:[^\s:'\"),]+))"
    )
    sanitized = absolute_path_pattern.sub("<sensitive-path>", sanitized)
    return sanitized


def _parse_traceback(stderr: str, stdout: str, workspace: Path) -> dict:
    sanitized = _sanitize_text(stderr or stdout, workspace)
    lines = sanitized.splitlines()

    frames = []
    frame_pattern = re.compile(
        r'^File "([^"]+)", line (\d+)(?:, in ([^)]+))?$'
    )
    for line in lines:
        match = frame_pattern.match(line.strip())
        if match:
            frame_file, line_number, function = match.groups()
            if frame_file.startswith("<workspace>/"):
                frame_file = frame_file.replace("<workspace>/", "", 1)
            elif frame_file.startswith("<workspace>\\"):
                frame_file = frame_file.replace("<workspace>\\", "", 1)
            elif frame_file not in (
                "<sensitive-path>",
                "<workspace>",
            ):
                continue

            frames.append({
                "file": frame_file.replace("\\", "/"),
                "line": int(line_number),
                "function": function,
            })

    error_type = None
    message = "The script failed without a readable exception message."
    exception_pattern = re.compile(
        r"^([\w.]*(?:Error|Exception|Warning|Interrupt)):\s*(.*)$"
    )
    for line in reversed(lines):
        match = exception_pattern.match(line.strip())
        if match:
            error_type = match.group(1)
            message = match.group(2).strip() or "No exception message was provided."
            break

    if error_type is None:
        for line in reversed(lines):
            if line.strip() and not line.strip().startswith("Traceback"):
                candidate = line.strip()
                if ": " in candidate:
                    possible_type, possible_message = candidate.split(": ", 1)
                    if re.fullmatch(r"[A-Za-z_][\w.]*", possible_type):
                        error_type = possible_type
                        message = possible_message
                        break

    return {
        "error_type": error_type,
        "message": message,
        "traceback": "\n".join(lines),
        "frames": frames,
    }


def execute_file(
    file_path,
    arguments=None,
    workspace_root: Path | None = None,
    max_file_size_bytes: int | None = None,
    timeout_seconds: int | None = None,
):
    """Execute an explicitly approved demonstration script and capture its result."""

    try:
        workspace = _approved_workspace(workspace_root)
        size_limit = _positive_int(
            max_file_size_bytes,
            "HYPERFLOW_MAX_FILE_SIZE_BYTES",
        )
        timeout = _positive_int(
            timeout_seconds,
            "HYPERFLOW_RUNTIME_TIMEOUT_SECONDS",
        )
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
        relative_path = resolved_path.relative_to(workspace).as_posix()
    except ValueError:
        return _failure(
            "outside_workspace",
            "File is outside the approved workspace.",
        )

    if relative_path not in APPROVED_DEMONSTRATION_SCRIPTS:
        return _failure(
            "untrusted_script",
            "Only explicitly approved demonstration scripts may be executed.",
            file=relative_path,
        )

    if not resolved_path.is_file():
        return _failure("missing_file", "File not found.", file=relative_path)

    if resolved_path.suffix.lower() != ".py":
        return _failure(
            "unsupported_file_type",
            "Only Python scripts are supported.",
            file=relative_path,
        )

    try:
        file_size = resolved_path.stat().st_size
    except OSError as error:
        return _failure("path_error", str(error), file=relative_path)

    if file_size > size_limit:
        return _failure(
            "file_too_large",
            f"File exceeds the configured {size_limit}-byte execution limit.",
            file=relative_path,
            max_file_size_bytes=size_limit,
            file_size_bytes=file_size,
        )

    script_arguments = [] if arguments is None else [str(argument) for argument in arguments]
    try:
        result = subprocess.run(
            [sys.executable, "-I", str(resolved_path), *script_arguments],
            capture_output=True,
            check=False,
            text=True,
            encoding="utf-8",
            timeout=timeout,
            cwd=str(workspace),
            env=_safe_environment(),
        )
    except subprocess.TimeoutExpired:
        return _failure(
            "execution_timeout",
            f"Script execution exceeded the {timeout}-second timeout.",
            file=relative_path,
            timeout_seconds=timeout,
        )
    except FileNotFoundError:
        return _failure(
            "python_interpreter_error",
            "The Python interpreter could not be started.",
            file=relative_path,
        )
    except OSError as error:
        return _failure(
            "execution_error",
            str(error),
            file=relative_path,
        )

    stdout = _sanitize_text(result.stdout, workspace).strip()
    stderr = _sanitize_text(result.stderr, workspace).strip()

    if result.returncode == 0:
        return {
            "success": True,
            "category": "execution_completed",
            "file": relative_path,
            "total_issues": 0,
            "issues": [],
            "stdout": stdout,
        }

    parsed = _parse_traceback(stderr, stdout, workspace)
    issue_file = relative_path
    issue_line = None
    if parsed["frames"]:
        for frame in reversed(parsed["frames"]):
            if frame["file"].startswith("demo_fixtures/"):
                issue_file = frame["file"]
                issue_line = frame["line"]
                break

    issues = [{
        "type": "runtime_error",
        "code": parsed["error_type"] or "RuntimeError",
        "message": parsed["message"],
        "file": issue_file,
        "line": issue_line,
        "column": None,
        "end_line": None,
        "end_column": None,
        "fix": None,
        "documentation_url": None,
        "status": "open",
    }]

    return {
        "success": True,
        "category": "runtime_error",
        "file": relative_path,
        "total_issues": 1,
        "issues": issues,
        "traceback": parsed["traceback"],
        "frames": parsed["frames"],
        "stdout": stdout,
    }


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python runtime_analyzer.py <approved-script.py> [script arguments]")
        sys.exit(2)

    results = execute_file(sys.argv[1], sys.argv[2:])
    print(json.dumps(results, indent=4))
    sys.exit(0 if results["success"] else 1)
