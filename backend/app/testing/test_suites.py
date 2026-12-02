"""Exercise the public application with real fitting and Jest, using disposable SQLite."""
import base64
import json
import subprocess
import sys
from pathlib import Path

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from backend.app.testing import api

WINE = Path(__file__).resolve().parents[3] / "demo_fixtures/gradient_boosting/good_gradient_boosting.py"
REGRESSION = """import pandas as pd
from sklearn.tree import DecisionTreeRegressor
from sklearn.model_selection import train_test_split

df = pd.read_csv("data.csv")
X = df.drop(columns=["target"])
y = df["target"]
X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.25, random_state=42)
model = DecisionTreeRegressor(max_depth=1, random_state=42)
model.fit(X_train, y_train)
"""


@pytest.fixture
def app(tmp_path, monkeypatch):
    monkeypatch.setenv("HYPERFLOW_TUNING_DB", str(tmp_path / "runs.sqlite3"))
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.syspath_prepend(str(api.ROOT.parents[1]))
    from app.main import app

    return app


def result(response, status=200):
    assert response.status_code == status, response.text
    return response.json()


def analyze(client, source, **kwargs):
    report = result(client.post("/model/analyze", json={"source": source}))
    model, = report["models"]
    assert model["mode"] == "automatic", model
    return {"source": source, "model_id": model["id"], **kwargs}


def save_suite(client, inputs, benchmarks):
    config = {**inputs, "benchmarks": benchmarks}
    preview = result(client.post("/testing/suites/preview", json=config))
    assert len(preview["cases"]) == len(benchmarks)
    assert all("actual" not in case for case in preview["cases"])
    # Analysis and preview do not write any model runs.
    assert not result(client.get("/model/runs"))
    return result(client.post("/testing/suites", json={**config, "name": "Project targets"}), 201)


def test_classification_suite_ranking_revision_and_mocked_ai(app, monkeypatch):
    from app.model import ai_adapter
    from app.testing import api as routes

    payloads = []

    def recommendation(payload, **kwargs):
        payloads.append(payload)
        return {"recommended_params": {"gradientboostingclassifier__max_depth": 3},
                "reasoning": "Try slightly deeper trees.", "expected_impact": "Better validation fit."}

    monkeypatch.setattr(ai_adapter, "request_team", recommendation)
    with TestClient(app) as client:
        inputs = analyze(client, WINE.read_text(encoding="utf8"))
        suite = save_suite(client, inputs, {"accuracy_score": 0.0, "f1_score": 1.0})
        assert suite["scope"] is None
        request = {**inputs, "approved": True, "metric": "f1_score", "benchmark_suite_id": suite["id"]}
        trained = result(client.post("/model/runs", json=request))
        run_id = trained["run_id"]
        assert trained["benchmark"]["status"] == "Fail"
        assert trained["benchmark"]["passed"] == 1
        proposal = result(client.post(f"/model/runs/{run_id}/recommend", json={"approved": True}))
        assert payloads and proposal["parent_run_id"] == run_id
        rerun = result(client.post(f"/model/runs/{run_id}/rerun", json={
            **inputs, "approved": True, "metric": "accuracy_score", "proposal_id": proposal["proposal_id"],
        }))
        assert rerun["parent_run_id"] == run_id
        assert rerun["benchmark"]["suite"]["id"] == suite["id"]
        hist = result(client.get("/model/runs"))
        assert len({row["comparison_scope"] for row in hist}) == 1
        assert {row["primary_metric"] for row in hist} == {"f1_score", "accuracy_score"}

    # Open a new application client after all requests close. SQLite is the source of truth.
    with TestClient(app) as client:
        original = result(client.get(f"/model/runs/{run_id}"))
        assert original["script_source"] == inputs["source"]
        assert original["benchmark"]["cases"][0]["actual"] == original["validation_metrics"]["accuracy_score"]
        revised = result(client.put(f"/testing/suites/{suite['id']}", json={
            "name": suite["name"], "revision": 1, "benchmarks": {"accuracy_score": 0.0},
        }))
        assert revised["revision"] == 2
        assert [row["benchmark"]["status"] for row in result(client.get("/model/runs"))] == ["Outdated", "Outdated"]
        assert result(client.post(f"/testing/runs/{run_id}/retest"))["status"] == "Pass"

        with monkeypatch.context() as patch:
            def unavailable(_):
                raise HTTPException(504, "Jest exceeded the 30-second time limit.")

            patch.setattr(routes, "execute_jest", unavailable)
            edited_source = inputs["source"].replace("max_depth=2", "max_depth=4")
            saved = result(client.post("/model/runs", json={**inputs, "source": edited_source, "approved": True}))
        assert saved["benchmark"]["suite"]["id"] == suite["id"]
        assert saved["benchmark"]["status"] == "Test Error"
        assert "time limit" in saved["benchmark"]["error"]
        assert result(client.get(f"/model/runs/{saved['run_id']}"))["validation_metrics"]

        result(client.delete(f"/testing/suites/{suite['id']}"))
        assert all(row["benchmark"]["status"] == "Outdated" for row in result(client.get("/model/runs")))
        result(client.post(f"/testing/runs/{run_id}/retest"), 409)
        assert len(result(client.get("/model/runs"))) == 3


def test_same_suite_applies_on_different_splits(app):
    with TestClient(app) as client:
        inputs = analyze(client, WINE.read_text(encoding="utf8"))
        suite = save_suite(client, inputs, {"accuracy_score": 0.0})
        request = {**inputs, "approved": True}
        default = result(client.post("/model/runs", json=request))
        custom = result(client.post("/model/runs", json={
            **request, "split_override": {"train": 60, "validation": 20, "test": 20},
        }))
        for run in (default, custom):
            assert run["benchmark"]["status"] == "Pass"
            assert run["benchmark"]["suite"]["id"] == suite["id"]
        hist = result(client.get("/model/runs"))
        assert len({row["comparison_scope"] for row in hist}) == 2
        result(client.post("/testing/suites", json={**inputs, "name": "Duplicate suite",
                      "benchmarks": {"accuracy_score": 0.5},
                      "split_override": {"train": 60, "validation": 20, "test": 20}}), 409)
        report = result(client.post(f"/testing/runs/{custom['run_id']}/retest"))
        assert report["suite"]["id"] == suite["id"]
        assert report["cases"][0]["actual"] == custom["validation_metrics"]["accuracy_score"]


def csv_upload(multiplier):
    csv = "feature,target\n" + "".join(f"{i},{multiplier * i + i % 7}\n" for i in range(80))
    return {"filename": "data.csv", "base64": base64.b64encode(csv.encode()).decode()}


def test_regression_uploaded_data_restore_match_and_retention(app):
    upload = csv_upload(3)
    with TestClient(app) as client:
        inputs = analyze(client, REGRESSION, upload=upload)
        suite = save_suite(client, inputs, {"mean_absolute_error": 1000, "mean_squared_error": 0})
        assert result(client.post("/testing/suites/match", json=inputs))["id"] == suite["id"]
        first = result(client.post("/model/runs", json={**inputs, "approved": True}))
        assert first["benchmark"]["status"] == "Fail"
        assert first["benchmark"]["passed"] == 1
        assert {case["direction"] for case in first["benchmark"]["cases"]} == {"min"}
        changed = result(client.post("/model/runs", json={**inputs, "upload": csv_upload(4), "approved": True}))
        assert changed["benchmark"]["status"] == "Not Tested"

    restarted = subprocess.run(
        [sys.executable, "-B", "-c",
         ("import json,sys; sys.path.insert(0,'backend'); from app.main import app; "
          "from fastapi.testclient import TestClient; client=TestClient(app); "
          "print(json.dumps(client.get(sys.argv[1]).json()))"), f"/testing/suites/{suite['id']}"],
        cwd=WINE.parents[2], timeout=30, capture_output=True, text=True, check=True,
    )
    assert json.loads(restarted.stdout.splitlines()[-1])["upload"] == upload
    with TestClient(app) as client:
        stored = result(client.get(f"/testing/suites/{suite['id']}"))
        assert stored["upload"] == upload and stored["source"] == REGRESSION
        # A resumed run omits the upload and the worker reuses the saved CSV.
        rerun = result(client.post(f"/model/runs/{first['run_id']}/rerun", json={
            "source": REGRESSION, "model_id": inputs["model_id"], "approved": True,
            "params": {"max_depth": 4},
        }))
        assert rerun["benchmark"]["suite"]["id"] == suite["id"]
        detail = result(client.get(f"/model/runs/{rerun['run_id']}"))
        original = result(client.get(f"/model/runs/{first['run_id']}"))
        assert detail["dataset"] == original["dataset"]
        assert detail["hyperparameters"]["max_depth"] == 4
        result(client.delete("/model/runs?confirm=true"))
        assert result(client.get(f"/testing/suites/{suite['id']}"))["upload"] == upload
        assert not result(client.get("/model/runs"))
