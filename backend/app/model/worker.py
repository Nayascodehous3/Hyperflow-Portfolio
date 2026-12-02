"""Bound execution time and keep script imports out of the web server."""
import contextlib
import json
import subprocess
import sys
from pathlib import Path

from .service import dispatch


def execute(body, root, db=None):
    if body["action"] not in {"baseline", "evaluate", "analyze", "split-preview"}:
        return dispatch(body, root, db)
    message = {"req": body, "root": str(Path(root).resolve()), "db": str(Path(db).resolve()) if db else None}
    proc = subprocess.run([sys.executable, "-B", "-m", "backend.app.model.worker"],
                          cwd=Path(__file__).resolve().parents[3], input=json.dumps(message),
                          text=True, capture_output=True, timeout=300)
    if proc.returncode:
        lines = proc.stderr.strip().splitlines()
        raise ValueError(lines[-1] if lines else "Execution worker failed")
    return json.loads(proc.stdout)


if __name__ == "__main__":
    try:
        with contextlib.redirect_stdout(sys.stderr):
            result = dispatch(**json.load(sys.stdin))
        print(json.dumps(result, allow_nan=False))
    except Exception as exc:
        sys.exit(str(exc) or type(exc).__name__)
