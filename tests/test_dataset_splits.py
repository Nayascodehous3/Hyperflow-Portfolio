"""Local split integration tests. External AI and the real history database are unused."""
import base64
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from pydantic import ValidationError
from sklearn.datasets import load_wine
from sklearn.model_selection import train_test_split

from backend.app.model.execution import partition_data, split_counts
from backend.app.model.history import History
from backend.app.model.schemas import DatasetSplit
from backend.app.model.service import dispatch, identify
from backend.app.testing.suites import BenchmarkStore


CUSTOM = {"train": 60, "validation": 20, "test": 20}
OTHER = {"train": 70, "validation": 15, "test": 15}
CLASSIFIER = """from sklearn.datasets import load_wine
from sklearn.model_selection import train_test_split
from sklearn.tree import DecisionTreeClassifier
X, y = load_wine(return_X_y=True)
X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=.25, random_state=42, stratify=y)
model = DecisionTreeClassifier(max_depth=2, random_state=42)
model.fit(X_train, y_train)
"""
REGRESSION = """import pandas as pd
from sklearn.model_selection import train_test_split
from sklearn.tree import DecisionTreeRegressor
df = pd.read_csv("uploaded.csv")
X = df.drop(columns=["target"])
y = df["target"]
X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=.25, random_state=42)
model = DecisionTreeRegressor(max_depth=2, random_state=42)
model.fit(X_train, y_train)
"""


class DatasetSplitTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.db = self.root / "runs.sqlite3"
        self.spec = {"task": "classifier", "stratify": True, "split": {"test_size": .25, "random_state": 42}}

    def run_model(self, action, source=CLASSIFIER, **kwargs):
        return dispatch({"action": action, "source": source, "approved": True, **kwargs}, self.root, self.db)["new_run"]

    def test_invalid_percentages_and_insufficient_rows(self):
        for invalid in ({"train": 60, "validation": 20, "test": 10},
                        {"train": 100, "validation": 0, "test": 0},
                        {"train": "60", "validation": 20, "test": 20},
                        {"train": float("nan"), "validation": 20, "test": 20}):
            with self.subTest(values=invalid), self.assertRaises(ValidationError):
                DatasetSplit.model_validate(invalid)
        with self.assertRaisesRegex(ValueError, "too small"):
            split_counts(2, CUSTOM)
        spec = {"task": "regressor", "split": {"random_state": 42}, "stratify": False, "metrics": {"r2_score": {}}}
        with self.assertRaisesRegex(ValueError, "R-squared"):
            partition_data(np.arange(5), np.arange(5), spec, CUSTOM)

    def test_script_defaults_reproduce_previous_partitions_and_scope(self):
        x, y = load_wine(return_X_y=True)
        default = partition_data(x, y, self.spec)
        pool, test, labels, holdout = train_test_split(x, y, test_size=.25, random_state=42, stratify=y)
        train, val, fitted, targets = train_test_split(pool, labels, test_size=.25, random_state=42, stratify=labels)
        legacy = {"train": (train, fitted), "validation": (val, targets), "refit": (pool, labels), "test": (test, holdout)}
        for key, pair in legacy.items():
            for observed, expected in zip(default[key], pair):
                np.testing.assert_array_equal(observed, expected)
        self.assertEqual(default["dataset_split"]["counts"], {"train": 99, "validation": 34, "test": 45})
        entry = {"mode": "automatic", "label": "Test", "metrics": {}, "recipe": self.spec}
        self.assertEqual(identify(entry, default, "source"), identify(entry, legacy, "source"))

    def test_custom_counts_stratification_and_reproducibility(self):
        _, y = load_wine(return_X_y=True)
        x = np.arange(len(y))
        # The override stratifies shuffled classifiers even if the script did not.
        spec = {**self.spec, "stratify": False}
        first = partition_data(x, y, spec, CUSTOM)
        second = partition_data(x, y, spec, CUSTOM)
        self.assertEqual(first["dataset_split"]["counts"], {"train": 107, "validation": 36, "test": 35})
        splits = []
        for key in ("train", "validation", "test"):
            np.testing.assert_array_equal(first[key][0], second[key][0])
            self.assertEqual(set(first[key][1]), set(y))
            splits.extend(first[key][0])
        self.assertEqual(sorted(splits), list(x))
        self.assertEqual(set(first["refit"][0]), set(first["train"][0]) | set(first["validation"][0]))
        with self.assertRaisesRegex(ValueError, "Dataset split is not possible|class missing"):
            partition_data(x, np.array([0] * (len(y) - 1) + [1]), spec, CUSTOM)

    def test_uploaded_regression_preview_and_run(self):
        rows = "x,target\n" + "".join(f"{i},{2*i}\n" for i in range(30))
        upload = {"filename": "values.csv", "base64": base64.b64encode(rows.encode()).decode()}
        preview = dispatch({"action": "split-preview", "source": REGRESSION, "upload": upload,
                            "split_override": CUSTOM}, self.root, self.db)
        self.assertFalse(self.db.exists())
        self.assertEqual(preview["counts"], {"train": 18, "validation": 6, "test": 6})
        record = self.run_model("baseline", source=REGRESSION, upload=upload, split_override=CUSTOM)
        self.assertEqual(record["scope"], preview.pop("scope"))
        self.assertEqual(record["dataset_split"], preview)
        self.assertIn("mean_absolute_error", record["validation_metrics"])
        self.assertIn("mean_absolute_error", record["test_metrics"])

    def test_ordered_regression_preserves_script_shuffle_behavior(self):
        spec = {"task": "regressor", "stratify": False, "split": {"test_size": .25, "shuffle": False}}
        labels = np.arange(10)
        data = partition_data(labels, labels, spec, CUSTOM)
        np.testing.assert_array_equal(data["train"][0], np.arange(6))
        np.testing.assert_array_equal(data["validation"][0], np.arange(6, 8))
        np.testing.assert_array_equal(data["test"][0], np.arange(8, 10))

    def test_ai_rerun_inherits_split_and_comparability_rejects_changes(self):
        saved = self.run_model("baseline", split_override=CUSTOM)
        proposal = dispatch({"action": "recommend", "approved": True, "parent_run_id": saved["run_id"]},
                            self.root, self.db, provider=lambda _: {
                                "recommended_params": {"max_depth": 3},
                                "reasoning": "Local fixture", "expected_impact": "Local fixture",
                            })
        rerun = self.run_model("evaluate", parent_run_id=saved["run_id"], proposal_id=proposal["proposal_id"])
        self.assertEqual(rerun["dataset_split"], saved["dataset_split"])
        self.assertEqual(rerun["hyperparameters"]["max_depth"], 3)
        self.assertEqual(History.group(rerun), History.group(saved))
        with self.assertRaisesRegex(ValueError, "inherit"):
            self.run_model("evaluate", parent_run_id=saved["run_id"], split_override=OTHER)
        different = self.run_model("baseline", split_override=OTHER)
        self.assertNotEqual(History.group(different), History.group(saved))
        self.assertEqual({r["run_id"] for r in History(self.db).comparable(saved)}, {saved["run_id"], rerun["run_id"]})

    def test_legacy_runs_share_benchmarks_across_splits(self):
        default = self.run_model("baseline")
        saved = self.run_model("baseline", split_override=CUSTOM)
        legacy = {key: value for key, value in default.items() if key != "dataset_split"}
        legacy["run_id"] = "legacy-default"
        History(self.db).save(legacy)
        rerun = self.run_model("evaluate", parent_run_id=legacy["run_id"], params={"max_depth": 3})
        self.assertEqual(rerun["dataset_split"]["source"], "script")
        self.assertEqual(History.group(legacy), History.group(rerun))
        self.assertNotEqual(History.group(default), History.group(saved))
        config = {"source_digest": default["source_digest"], "model_id": default["validation_entry"]["id"],
                  "model_name": default["model_name"], "dataset": default["dataset"],
                  "name": "Test", "benchmarks": {"accuracy_score": .5}, "directions": default["directions"]}
        store = BenchmarkStore(History(self.db))
        # Legacy suites may still contain split fields, which no longer restrict them.
        suite = store.save({**config, "split_override": OTHER, "expected_scope": "old-partitions"}, None, None)
        self.assertEqual(store.resolve(saved)["id"], suite["id"])
        self.assertEqual(store.resolve(legacy)["id"], suite["id"])
        self.assertFalse(store.matches_run(suite, {**saved, "validation_metrics": {}}))
        self.assertFalse(store.matches_run(suite, {**saved, "benchmark_identity": ["other-model"]}))
        # A legacy run with a stored result can still retest its original suite.
        old_suite = {**suite, "benchmark_identity": None, "dataset": {"source": "custom contract"}}
        old_run = {**legacy, "validation_entry": {}, "dataset": {}}
        self.assertFalse(store.matches_run(old_suite, old_run))
        self.assertTrue(store.matches_run(old_suite, old_run, prior_report=True))

    def test_workspace_csv_content_identity_is_independent_of_split(self):
        source = REGRESSION.replace("uploaded.csv", "workspace.csv")
        path = self.root / "workspace.csv"
        path.write_text("x,target\n" + "".join(f"{i},{i}\n" for i in range(30)), encoding="utf8")
        first = self.run_model("baseline", source=source, split_override=CUSTOM)
        second = self.run_model("baseline", source=source, split_override=OTHER)
        self.assertEqual(first["benchmark_identity"], second["benchmark_identity"])
        self.assertNotEqual(History.group(first), History.group(second))
        path.write_text("x,target\n" + "".join(f"{i},{2*i}\n" for i in range(30)), encoding="utf8")
        changed = self.run_model("baseline", source=source, split_override=CUSTOM)
        self.assertNotEqual(first["benchmark_identity"], changed["benchmark_identity"])

    def test_contract_preview_declines_override_without_running_script(self):
        source = """HYPERFLOW = {"params": {}, "metrics": {"score": "max"}}
def prepare_data(): raise RuntimeError("should not execute")
def create_model(params): pass
def train(model, data, params): pass
def evaluate(model, split): pass
"""
        req = {"action": "split-preview", "source": source}
        self.assertEqual(dispatch(req, self.root, self.db), {"source": "contract"})
        with self.assertRaisesRegex(ValueError, "contracts control"):
            dispatch({**req, "split_override": CUSTOM}, self.root, self.db)


if __name__ == "__main__":
    unittest.main()
