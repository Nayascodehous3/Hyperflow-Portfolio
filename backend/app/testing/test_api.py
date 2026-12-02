import sqlite3
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from subprocess import TimeoutExpired

import pytest
from fastapi.testclient import TestClient

from backend.app.model.history import History
from backend.app.testing import api


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.syspath_prepend(str(api.ROOT.parents[1]))
    from app.main import app

    db = tmp_path / "history.sqlite3"
    monkeypatch.setenv("HYPERFLOW_TUNING_DB", str(db))
    store = History(db)
    for run_id, metric, value, direction in [("classifier", "accuracy_score", .94, "max"),
                                            ("regressor", "mean_absolute_error", .3, "min")]:
        store.save({"run_id": run_id, "scope": run_id, "parent_run_id": None, "proposal_id": None,
                    "validation_metrics": {metric: value}, "test_metrics": {metric: .99},
                    "directions": {metric: direction}})
    with TestClient(app) as test_client:
        yield test_client
    with closing(sqlite3.connect(db)) as connection:
        assert connection.execute("SELECT count(*) FROM runs").fetchone() == (2,)
        assert connection.execute("SELECT count(*) FROM proposals").fetchone() == (0,)


def test_preview_and_input_errors(client):
    body = {"run_id": "classifier", "benchmarks": {"accuracy_score": .95}}
    plan = client.post("/testing/preview", json=body)
    assert plan.status_code == 200
    assert plan.json()["split"] == "validation"
    threshold, = plan.json()["cases"]
    assert threshold["direction"] == "max" and threshold["target"] == .95
    assert "actual" not in threshold
    for invalid in ({"unknown": .5}, {"accuracy_score": 1.5}, {"accuracy_score": True}, {}):
        assert client.post("/testing/preview", json={**body, "benchmarks": invalid}).status_code == 422
    assert client.post("/testing/preview", json={**body, "run_id": "missing"}).status_code == 404


def test_real_jest_runs_two_isolated_requests(client):
    def run(run_id, metric, threshold):
        response = client.post("/testing/run", json={"run_id": run_id, "benchmarks": {metric: threshold}})
        assert response.status_code == 200, response.text
        return response.json()

    with ThreadPoolExecutor(max_workers=2) as pool:
        classification = pool.submit(run, "classifier", "accuracy_score", .95)
        regression = pool.submit(run, "regressor", "mean_absolute_error", .3)
        failed, passed = classification.result(), regression.result()
    assert failed["total"] == 1 and failed["failed"] == 1
    assert failed["cases"][0]["actual"] == .94 and failed["cases"][0]["target"] == .95
    assert failed["cases"][0]["failure"] and failed["cases"][0]["status"] == "failed"
    assert passed["passed"] == 1 and passed["failed"] == 0
    assert passed["cases"][0]["actual"] == .3 and passed["cases"][0]["direction"] == "min"


def test_execution_errors_are_separate_from_failed_assertions(client, monkeypatch):
    # Registration uses app.testing, while the test runner package can also be imported from backend.app.
    from app.testing import api as active_api

    body = {"run_id": "classifier", "benchmarks": {"accuracy_score": .9}}
    with monkeypatch.context() as patch:
        patch.setattr(active_api.shutil, "which", lambda _: None)
        assert client.post("/testing/run", json=body).status_code == 503
    with monkeypatch.context() as patch:
        def timeout(*args, **kwargs):
            raise TimeoutExpired(args[0], kwargs["timeout"])

        patch.setattr(active_api.subprocess, "run", timeout)
        assert client.post("/testing/run", json=body).status_code == 504
