"""Bound execution time and keep script imports out of the web server."""
import contextlib
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from .service import dispatch


def execute(body, root, db=None, progress=None):
    if body["action"] not in {"baseline", "evaluate", "analyze", "split-preview"}:
        return dispatch(body, root, db, progress=progress)
    message = {"req": body, "root": str(Path(root).resolve()), "db": str(Path(db).resolve()) if db else None}
    command = [sys.executable, "-B", "-m", "backend.app.model.worker"]
    if progress is None:
        proc = subprocess.run(command, cwd=Path(__file__).resolve().parents[3], input=json.dumps(message),
                              text=True, capture_output=True, timeout=300)
        if proc.returncode:
            lines = proc.stderr.strip().splitlines()
            raise ValueError(lines[-1] if lines else "Execution worker failed")
        return json.loads(proc.stdout)

    with tempfile.TemporaryDirectory(prefix="hyperflow-live-run-") as temp:
        status_path = Path(temp) / "progress.json"
        stdout_path = Path(temp) / "stdout.log"
        stderr_path = Path(temp) / "stderr.log"
        message["progress_path"] = str(status_path)
        with stdout_path.open("w", encoding="utf-8") as stdout_file, stderr_path.open("w", encoding="utf-8") as stderr_file:
            proc = subprocess.Popen(command, cwd=Path(__file__).resolve().parents[3],
                                    stdin=subprocess.PIPE, stdout=stdout_file, stderr=stderr_file, text=True)
            try:
                proc.stdin.write(json.dumps(message))
                proc.stdin.close()
                deadline = time.monotonic() + 300
                last_progress = None
                while proc.poll() is None:
                    if status_path.is_file():
                        try:
                            current = json.loads(status_path.read_text(encoding="utf-8"))
                        except (OSError, json.JSONDecodeError):
                            current = None
                        if current is not None and current != last_progress:
                            progress(current)
                            last_progress = current
                    if time.monotonic() >= deadline:
                        proc.kill()
                        raise subprocess.TimeoutExpired(command, 300)
                    time.sleep(0.1)
                if status_path.is_file():
                    try:
                        current = json.loads(status_path.read_text(encoding="utf-8"))
                        if current != last_progress:
                            progress(current)
                    except (OSError, json.JSONDecodeError):
                        pass
            except BaseException:
                if proc.poll() is None:
                    proc.kill()
                proc.wait()
                raise
            stdout_file.flush()
            stderr_file.flush()
            stdout = stdout_path.read_text(encoding="utf-8")
            stderr = stderr_path.read_text(encoding="utf-8")
        if proc.returncode:
            lines = stderr.strip().splitlines()
            raise ValueError(lines[-1] if lines else "Execution worker failed")
        return json.loads(stdout)


if __name__ == "__main__":
    try:
        with contextlib.redirect_stdout(sys.stderr):
            message = json.load(sys.stdin)
            progress_path = message.pop("progress_path", None)

            def write_progress(update):
                if not progress_path:
                    return
                target = Path(progress_path)
                temporary = target.with_suffix(".tmp")
                temporary.write_text(json.dumps(update, allow_nan=False), encoding="utf-8")
                os.replace(temporary, target)

            result = dispatch(**message, progress=write_progress if progress_path else None)
        print(json.dumps(result, allow_nan=False))
    except Exception as exc:
        sys.exit(str(exc) or type(exc).__name__)
