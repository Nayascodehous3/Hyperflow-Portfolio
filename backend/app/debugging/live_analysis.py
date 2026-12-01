"""Live Ruff diagnostics for Python source in the HyperFlow editor."""

import json
import subprocess
import sys
from pathlib import Path

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

router = APIRouter(prefix="/api/debug", tags=["Live Analysis"])
MAX_SOURCE_CHARACTERS = 100_000
ANALYSIS_TIMEOUT_SECONDS = 5
WORKSPACE_ROOT = Path(__file__).resolve().parents[3]


class LiveAnalysisRequest(BaseModel):
    code: str = Field(max_length=MAX_SOURCE_CHARACTERS)


def _severity(rule_code: str | None) -> str:
    """Mark likely correctness errors red; other lint findings are warnings."""
    if rule_code and (
        rule_code.startswith("E9")
        or rule_code.startswith(("F63", "F7", "F82"))
    ):
        return "error"
    return "warning"


@router.post("/analyze")
def analyze_source(request: LiveAnalysisRequest):
    if not request.code.strip():
        return {
            "success": True,
            "category": "analysis_completed",
            "total_issues": 0,
            "issues": [],
        }

    try:
        result = subprocess.run(
            [
                sys.executable,
                "-m",
                "ruff",
                "check",
                "--output-format",
                "json",
                "--stdin-filename",
                "untitled_model.py",
                "-",
            ],
            input=request.code,
            capture_output=True,
            check=False,
            text=True,
            encoding="utf-8",
            timeout=ANALYSIS_TIMEOUT_SECONDS,
            cwd=str(WORKSPACE_ROOT),
        )
    except subprocess.TimeoutExpired as error:
        raise HTTPException(
            status_code=504,
            detail="Ruff analysis timed out. Try a smaller code sample.",
        ) from error
    except OSError as error:
        raise HTTPException(
            status_code=503,
            detail="Ruff could not be started by the backend Python environment.",
        ) from error

    if "No module named ruff" in result.stderr:
        raise HTTPException(
            status_code=503,
            detail="Ruff is not installed in the backend Python environment.",
        )
    if result.returncode not in (0, 1):
        raise HTTPException(
            status_code=500,
            detail="Ruff could not analyze the code with the current backend configuration.",
        )

    try:
        diagnostics = json.loads(result.stdout)
    except json.JSONDecodeError as error:
        raise HTTPException(
            status_code=500,
            detail="Ruff returned an unreadable analysis result.",
        ) from error
    if not isinstance(diagnostics, list):
        raise HTTPException(
            status_code=500,
            detail="Ruff returned an unexpected analysis result.",
        )

    issues = []
    for diagnostic in diagnostics:
        location = diagnostic.get("location") or {}
        end_location = diagnostic.get("end_location") or {}
        rule_code = diagnostic.get("code")
        issues.append(
            {
                "type": "static_analysis",
                "severity": _severity(rule_code),
                "code": rule_code,
                "message": diagnostic.get("message", "Ruff finding."),
                "file": "untitled_model.py",
                "line": location.get("row"),
                "column": location.get("column"),
                "end_line": end_location.get("row"),
                "end_column": end_location.get("column"),
                "documentation_url": diagnostic.get("url"),
                "fix_available": diagnostic.get("fix") is not None,
                "status": "open",
            }
        )

    has_errors = any(issue["severity"] == "error" for issue in issues)
    return {
        "success": True,
        "category": "coding_issues_found" if issues else "analysis_completed",
        "total_issues": len(issues),
        "error_count": sum(issue["severity"] == "error" for issue in issues),
        "warning_count": sum(issue["severity"] == "warning" for issue in issues),
        "issues": issues,
        "has_errors": has_errors,
    }
