"""Generate and execute Jest checks against a saved validation record."""
import json
import math
import os
import shutil
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Annotated

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict, Field, FiniteFloat, StringConstraints

from ..model.datasets import benchmark_identity, decode_upload, script_dataset
from ..model.execution import automatic_dataset, dataset_content
from ..model.history import History
from ..model.schemas import Upload
from ..model.worker import execute
from .suites import BenchmarkStore

router = APIRouter(prefix="/testing", tags=["Model testing"])
ROOT = Path(__file__).resolve().parent
Metric = Annotated[str, StringConstraints(min_length=1, max_length=100)]
MAX_BENCHMARKS = 50
UNIT_SCORES = {"accuracy_score", "balanced_accuracy_score", "precision_score",
               "recall_score", "f1_score", "roc_auc", "roc_auc_score"}
NONNEGATIVE_ERRORS = {"mae", "mse", "rmse", "mean_absolute_error", "mean_squared_error",
                      "root_mean_squared_error"}


Thresholds = Annotated[dict[Metric, Annotated[FiniteFloat, Field(strict=True)]],
                       Field(min_length=1, max_length=MAX_BENCHMARKS)]


class DraftInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    source: str = Field(min_length=1, max_length=1048576)
    model_id: str = Field(min_length=1, max_length=128)
    upload: Upload | None = None
    # Accepted for older clients. Split settings are irrelevant to benchmark suites.
    split_override: dict | None = None


class Draft(DraftInput):
    benchmarks: Thresholds


class SaveSuite(Draft):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]


class UpdateSuite(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
    benchmarks: Thresholds
    revision: int = Field(ge=1)


class SuiteRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    run_id: str = Field(min_length=1, max_length=128)
    benchmarks: Thresholds


def build_suite(body):
    try:
        run = History().run(body.run_id)
    except ValueError as exc:
        raise HTTPException(404, "Saved experiment was not found.") from exc

    return run_manifest(run, body.benchmarks)


def make_cases(thresholds, directions, scores=None):
    cases = []
    for metric, threshold in thresholds.items():
        direction = directions.get(metric)
        if direction not in ("min", "max"):
            raise HTTPException(422, f"{metric} is not a supported validation metric for this model.")
        if scores is not None:
            value = scores.get(metric)
            if type(value) not in (float, int) or not math.isfinite(value):
                raise HTTPException(422, f"{metric} has no usable validation score in this run.")
        if ((metric in UNIT_SCORES and not 0 <= threshold <= 1)
                or (metric in NONNEGATIVE_ERRORS and threshold < 0)
                or (metric == "r2_score" and threshold > 1)):
            raise HTTPException(422, f"The threshold is outside the valid range for {metric}.")
        cases.append({"name": f"{metric} meets its validation benchmark", "metric": metric,
                      "direction": direction, "target": threshold})
        if scores is not None:
            cases[-1]["actual"] = value
    return cases


def run_manifest(run, thresholds):
    return {"run_id": run["run_id"], "split": "validation",
            "cases": make_cases(thresholds, run.get("directions") or {}, run.get("validation_metrics") or {})}


@router.post("/preview")
def preview(body: SuiteRequest):
    suite = build_suite(body)
    return {**suite, "cases": [{k: v for k, v in case.items() if k != "actual"} for case in suite["cases"]]}


@router.post("/run")
def run_tests(body: SuiteRequest):
    return execute_jest(build_suite(body))


def execute_jest(suite):
    node = shutil.which("node")
    jest = ROOT / "node_modules" / "jest" / "bin" / "jest.js"
    if not node or not jest.is_file():
        raise HTTPException(503, "Jest is unavailable. Install Node.js and run npm ci in backend/app/testing.")

    try:
        with TemporaryDirectory(prefix="hyperflow-testing-") as directory:
            manifest = Path(directory) / "suite.json"
            report = Path(directory) / "result.json"
            manifest.write_text(json.dumps(suite["cases"], allow_nan=False), encoding="utf-8")
            env = {**os.environ, "HYPERFLOW_TEST_SUITE": str(manifest)}
            proc = subprocess.run(
                [node, str(jest), "--config", str(ROOT / "jest.config.cjs"),
                 "--runInBand", "--no-cache", "--ci", "--json", "--outputFile", str(report)],
                cwd=ROOT, env=env, capture_output=True, timeout=30, check=False,
            )
            if proc.returncode not in (0, 1):
                raise ValueError("Unexpected Jest exit code.")
            output = json.loads(report.read_text(encoding="utf-8"))
    except subprocess.TimeoutExpired as exc:
        raise HTTPException(504, "Jest exceeded the 30-second time limit.") from exc
    except (OSError, ValueError) as exc:
        raise HTTPException(502, "Jest could not complete the suite. Check the local Jest installation.") from exc

    cases = suite["cases"]
    try:
        assertions = {test["title"]: test["status"] for file in output["testResults"]
                      for test in file["assertionResults"]}
        complete = (not output.get("numRuntimeErrorTestSuites") and len(assertions) == len(cases)
                    and all(assertions.get(case["name"]) in ("passed", "failed") for case in cases))
    except (AttributeError, KeyError, TypeError):
        complete = False
    if not complete:
        raise HTTPException(502, "Jest did not return a result for every generated check.")
    results = []
    for case in cases:
        status = assertions[case["name"]]
        failure = None
        if status == "failed":
            relation = "at least" if case["direction"] == "max" else "at most"
            failure = f"Observed {case['actual']:.6g}. Expected {relation} {case['target']:.6g}."
        results.append({**case, "status": status, "failure": failure})
    passed = sum(r["status"] == "passed" for r in results)
    return {**suite, "cases": results, "total": len(results), "passed": passed, "failed": len(results) - passed}


def upload_data(body):
    try:
        return decode_upload(body.upload.model_dump()) if body.upload else (None, None)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


def describe_model(body, require_dataset=True):
    dataset, blob = upload_data(body)
    root = Path(os.getenv("HYPERFLOW_TUNING_ROOT", "."))
    try:
        analysis = execute({"action": "analyze", "source": body.source}, root)
    except subprocess.TimeoutExpired as exc:
        raise HTTPException(408, "Model analysis timed out.") from exc
    except (ValueError, OSError) as exc:
        raise HTTPException(422, str(exc)) from exc
    entry = next((model for model in analysis["models"] if model["id"] == body.model_id
                  and model["mode"] in ("automatic", "contract")), None)
    if not entry:
        raise HTTPException(422, "Select an executable model from this script.")
    spec = entry.get("recipe", {}).get("dataset", {})
    if dataset and entry["mode"] == "automatic" and spec.get("csv") not in ("uploaded.csv", dataset["name"]):
        raise HTTPException(422, "Read uploaded.csv or the exact uploaded filename in your CSV script.")
    if not dataset:
        content = None
        if "csv" in spec:
            try:
                content = dataset_content(*automatic_dataset(entry, root))
            except (ValueError, OSError, KeyError) as exc:
                if require_dataset:
                    raise HTTPException(422, "Cannot identify the workspace dataset. Upload the CSV or check its path and target column.") from exc
        dataset = script_dataset(entry, content)
    config = {"source": body.source, "source_digest": analysis["source_digest"], "model_id": entry["id"],
              "model_name": entry["label"], "dataset": dataset, "directions": entry["metrics"],
              "benchmark_identity": benchmark_identity(entry, dataset, analysis["source_digest"])}
    return config, blob


def describe_draft(body):
    config, blob = describe_model(body)
    config["benchmarks"] = body.benchmarks
    return config, blob, make_cases(body.benchmarks, config["directions"])


def public_suite(suite):
    return {key: value for key, value in suite.items() if key not in ("source", "source_digest", "upload", "benchmark_identity", "expected_scope", "split_override", "dataset_split")}


@router.post("/suites/preview")
def preview_draft(body: Draft):
    config, _, cases = describe_draft(body)
    return {"split": "validation", "cases": cases, "dataset": config["dataset"]}


@router.post("/suites/match")
def match_suite(body: DraftInput):
    config, _ = describe_model(body, require_dataset=False)
    suite = BenchmarkStore().match(config)
    return public_suite(suite) if suite else None


@router.get("/suites")
def list_suites():
    return [public_suite(suite) for suite in BenchmarkStore().list()]


@router.post("/suites", status_code=201)
def create_suite(body: SaveSuite):
    config, blob, _ = describe_draft(body)
    suite = BenchmarkStore().save({**config, "name": body.name}, config["dataset"]["id"] if blob is not None else None, blob)
    return public_suite(suite)


@router.get("/suites/{suite_id}")
def get_suite(suite_id: str):
    store = BenchmarkStore()
    restored = store.restore(store.get(suite_id))
    for key in ("benchmark_identity", "expected_scope", "split_override", "dataset_split"):
        restored.pop(key, None)
    return restored


@router.put("/suites/{suite_id}")
def update_suite(suite_id: str, body: UpdateSuite):
    store = BenchmarkStore()
    suite = store.get(suite_id)
    make_cases(body.benchmarks, suite["directions"])
    return public_suite(store.save({"name": body.name, "benchmarks": body.benchmarks},
                                  None, None, suite_id, body.revision))


@router.delete("/suites/{suite_id}")
def delete_suite(suite_id: str):
    BenchmarkStore().delete(suite_id)
    return {"deleted": True}


def run_benchmarks(store, run, suite):
    try:
        result = execute_jest(run_manifest(run, suite["benchmarks"]))
        report = {**result, "status": "Fail" if result["failed"] else "Pass"}
    except HTTPException as exc:
        report = {"status": "Test Error", "error": str(exc.detail)}
    return store.record(run, suite, report)


@router.post("/runs/{run_id}/retest")
def retest(run_id: str):
    store = BenchmarkStore()
    try:
        run = store.history.run(run_id)
    except ValueError as exc:
        raise HTTPException(404, str(exc)) from exc
    suite = store.resolve(run)
    if not suite:
        raise HTTPException(409, "There is no active suite for this experiment.")
    return run_benchmarks(store, run, suite)


def after_training(run, requested):
    store = BenchmarkStore()
    suite = store.resolve(run, requested)
    previous = store.reports([run], include_details=True)[run["run_id"]]
    if suite and previous["status"] in ("Not Tested", "Outdated", "Test Error"):
        previous = run_benchmarks(store, run, suite)
    if requested and (not suite or requested != suite["id"]):
        previous["notice"] = ("A different benchmark suite already applies to this configuration."
                              if suite else "The selected benchmark suite does not match this configuration.")
    return previous
