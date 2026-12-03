import json
import logging
import os
import sqlite3
import threading
import time
import uuid
from datetime import datetime, timezone
from functools import partial
from pathlib import Path
from subprocess import TimeoutExpired

from fastapi import APIRouter, FastAPI, HTTPException, Request
from starlette.routing import NoMatchFound

from ..testing.api import after_training
from ..testing.suites import BenchmarkStore
from . import ai_adapter, schemas
from .history import History
from .service import dispatch, summarize, view
from .worker import execute

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/model", tags=["Model experiments"])
_activity_lock = threading.Lock()
_activity: dict[str, dict] = {}
_ACTIVITY_RETENTION_SECONDS = 30 * 60


def _record_activity(run_id: str, update: dict) -> None:
    with _activity_lock:
        current = _activity.get(run_id)
        if current is None:
            return
        current.update(update)
        current["updated_at"] = datetime.now(timezone.utc).isoformat()
        current["updated_epoch"] = time.time()


def _activity_snapshot() -> list[dict]:
    now = time.time()
    with _activity_lock:
        expired = [key for key, item in _activity.items()
                   if item["status"] != "running" and now - item["updated_epoch"] > _ACTIVITY_RETENTION_SECONDS]
        for key in expired:
            _activity.pop(key, None)
        return sorted(({key: value for key, value in item.items() if key != "updated_epoch"}
                       for item in _activity.values()), key=lambda item: item["started_at"], reverse=True)[:12]


def operation(action, body, *, provider=None, **extra):
    req = {**body.model_dump(exclude_none=True), **extra, "action": action}
    if req.get("trust_contract") and os.getenv("HYPERFLOW_TRUST_LOCAL_CONTRACTS") != "1":
        raise HTTPException(403, "Local trusted contract execution is disabled")
    activity_id = None
    progress_callback = None
    if action in {"baseline", "evaluate"}:
        activity_id = uuid.uuid4().hex
        started_at = datetime.now(timezone.utc).isoformat()
        with _activity_lock:
            _activity[activity_id] = {
                "id": activity_id, "status": "running", "phase": "Starting model evaluation",
                "model_name": req.get("model_id", "Model run"),
                "dataset_name": None, "validation_metrics": {}, "test_metrics": {},
                "started_at": started_at, "updated_at": started_at, "updated_epoch": time.time(),
            }

        def progress_callback(update):
            _record_activity(activity_id, update)

    try:
        root = Path(os.getenv("HYPERFLOW_TUNING_ROOT", "."))
        if provider is None:
            result = execute(req, root, progress=progress_callback)
        else:
            result = dispatch(req, root, provider=provider)
        if "new_run" not in result:
            return result
        summary = summarize(result)
        try:
            summary["benchmark"] = after_training(result["new_run"], req.get("benchmark_suite_id"))
        except (HTTPException, sqlite3.Error, OSError):
            logger.exception("Benchmark processing failed for run %s", summary["run_id"])
            summary["benchmark"] = {"status": "Test Error", "error": "Could not save benchmark results."}
        if activity_id:
            run = result.get("new_run", {})
            _record_activity(activity_id, {
                "status": "completed", "phase": "Training run complete",
                "run_id": run.get("run_id"), "model_name": run.get("model_name", "Model run"),
                "dataset_name": (run.get("dataset") or {}).get("name"),
                "validation_metrics": run.get("validation_metrics") or {},
                "test_metrics": run.get("test_metrics") or {},
                "duration_seconds": run.get("duration_seconds"),
            })
        return summary
    except TimeoutExpired as exc:
        if activity_id:
            _record_activity(activity_id, {"status": "failed", "phase": "Run timed out after five minutes."})
        raise HTTPException(408, "Execution exceeded five minutes") from exc
    except (ValueError, OSError) as exc:
        if activity_id:
            _record_activity(activity_id, {"status": "failed", "phase": "Run failed. See the model run message for details."})
        raise HTTPException(400, str(exc)) from exc
    except Exception:
        if activity_id:
            _record_activity(activity_id, {"status": "failed", "phase": "Run failed. See the model run message for details."})
        raise


@router.get("/activity")
def training_activity():
    """Return live training stages and a short window of recently completed runs."""
    return {"runs": _activity_snapshot(), "refresh_interval_ms": 1500}


@router.post("/analyze", response_model=schemas.Analysis)
def analyze(body: schemas.Script):
    report = operation("analyze", body)
    return {**report, "contract_execution_enabled": os.getenv("HYPERFLOW_TRUST_LOCAL_CONTRACTS") == "1"}


@router.post("/split-preview")
def split_preview(body: schemas.SplitPreview):
    return operation("split-preview", body)


@router.post("/runs", response_model=schemas.Summary, response_model_exclude_unset=True)
def baseline(body: schemas.Baseline):
    return operation("baseline", body)


@router.get("/runs", response_model=list[schemas.ListItem])
def history(scope: str | None = None, model_name: str | None = None, dataset_id: str | None = None,
            metric: str | None = None, experiment_type: str | None = None):
    store = History()
    records = [(run, store.group(run)) for run in store.records()]
    if scope is not None:
        groups = {group for run, group in records if run["scope"] == scope}
        records = [(run, group) for run, group in records if group in groups]
    best = {}
    for run, group in records:
        for name, value in run.get("validation_metrics", {}).items():
            if group[0] == "unverified" or run.get("directions", {}).get(name) not in {"max", "min"}:
                continue
            key = (group, name)
            ranked = value if run["directions"][name] == "max" else -value
            if key not in best or ranked > best[key][0]:
                best[key] = (ranked, run["run_id"])
    benchmarks = BenchmarkStore(store).reports([run for run, _ in records])
    rows = []
    for run, group in records:
        name = metric or run["primary_metric"]
        if ((model_name and model_name != run["model_name"]) or (dataset_id and dataset_id != run.get("dataset_id"))
                or (experiment_type and experiment_type != run["source"]) or (metric and metric not in run.get("validation_metrics", {}))):
            continue
        best_metrics = [key for key in run.get("validation_metrics", {})
                        if best.get((group, key), (None, None))[1] == run["run_id"]]
        rows.append({**run, "benchmark": benchmarks[run["run_id"]], "best_metrics": best_metrics, "comparison_scope": json.dumps(group),
                     "ranking_metric": name, "is_best": name in best_metrics})
    return rows


@router.delete("/runs/{run_id}")
def delete_run(run_id: str, confirm: bool = False):
    if not confirm:
        raise HTTPException(400, "Confirm deletion first.")
    try:
        History().delete(run_id)
    except KeyError as exc:
        raise HTTPException(404, "Unknown run ID.") from exc
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc
    return {"deleted": True}


@router.delete("/runs")
def clear_runs(confirm: bool = False):
    if not confirm:
        raise HTTPException(400, "Confirm clearing all history first.")
    History().delete()
    return {"deleted": True}


@router.get("/runs/{run_id}", response_model=schemas.Record)
def detail(run_id: str):
    try:
        store = History()
        run = store.run(run_id)
    except ValueError as exc:
        raise HTTPException(404, str(exc)) from exc
    return {**run, "benchmark": BenchmarkStore(store).reports([run], include_details=True)[run_id]}


@router.post("/runs/{run_id}/recommend", response_model=schemas.Preview | schemas.Proposal)
def recommend(run_id: str, body: schemas.Recommend, request: Request):
    detail(run_id)
    provider = None
    server = request.scope.get("server")
    try:
        ai_path = request.app.url_path_for("recommend_hyperparams")
    except NoMatchFound:
        ai_path = None
    if server and isinstance(server[1], int) and server[1] > 0 and ai_path:
        # Use the ASGI server socket, independent of client Host headers.
        host, port = server
        host = {"0.0.0.0": "127.0.0.1", "::": "::1"}.get(host, host)
        if ":" in host:
            host = f"[{host}]"
        provider = partial(ai_adapter.request_team, default_endpoint=f"http://{host}:{port}{ai_path}")
    return operation("recommend", body, provider=provider, parent_run_id=run_id)


@router.post("/runs/{run_id}/rerun", response_model=schemas.Summary, response_model_exclude_unset=True)
def rerun(run_id: str, body: schemas.Rerun):
    detail(run_id)
    return operation("evaluate", body, parent_run_id=run_id)


@router.get("/runs/{run_id}/compare", response_model=schemas.Comparison, response_model_exclude_unset=True)
def comparison(run_id: str, metric: str | None = None):
    run = detail(run_id)
    try:
        return summarize(view(History(), run, metric))
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


app = FastAPI(title="HyperFlow tuning")
app.include_router(router)
