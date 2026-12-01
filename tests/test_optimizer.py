import json
import os
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from app.model import optimizer
from app.model.schemas import OptimizationResponse


class OptimizerValidationRewardTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.env = patch.dict(os.environ, {
            "HYPERFLOW_EXPERIMENTS_DB": os.path.join(self.temp_dir.name, "runs.sqlite3")
        })
        self.env.start()
        self.addCleanup(self.env.stop)
        self.addCleanup(self.temp_dir.cleanup)

    def test_search_ignores_legacy_holdout_rewards_and_tests_only_best(self):
        # Build the pre-migration schema exactly as older project DBs have it.
        connection = sqlite3.connect(optimizer._database_path())
        try:
            connection.execute("""CREATE TABLE experiment_runs (
                id INTEGER PRIMARY KEY AUTOINCREMENT, created_at TEXT NOT NULL,
                model_name TEXT NOT NULL, dataset_name TEXT NOT NULL, status TEXT NOT NULL,
                hyperparameters TEXT NOT NULL, metrics TEXT NOT NULL, objective TEXT NOT NULL,
                reward REAL NOT NULL, optimizer_strategy TEXT)""")
            connection.execute(
                """INSERT INTO experiment_runs
                   (created_at, model_name, dataset_name, status, hyperparameters,
                    metrics, objective, reward, optimizer_strategy)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    "2026-01-01T00:00:00+00:00", optimizer.MODEL_NAME,
                    optimizer.DATASET_NAME, "completed",
                    json.dumps({"learning_rate": 0.1, "n_estimators": 100, "max_depth": 3}),
                    json.dumps({"accuracy": 1.0}), "accuracy", 1.0, "legacy",
                ),
            )
            connection.commit()
        finally:
            connection.close()

        # Startup migration adds the new nullable validation_metrics column;
        # old holdout-only records get an empty validation reward.
        legacy = optimizer.list_experiments()
        self.assertEqual(legacy[0]["validation_metrics"], {})

        with patch.object(optimizer, "_evaluate_selected_holdout", wraps=optimizer._evaluate_selected_holdout) as holdout:
            result = optimizer.optimize(trials=2, objective="accuracy", exploration_rate=0.0)

        self.assertEqual(result["runs"][0]["optimizer_strategy"], "explore")
        self.assertEqual(holdout.call_count, 1)
        self.assertEqual(sum(bool(run["metrics"]) for run in result["runs"]), 1)
        for run in result["runs"]:
            self.assertAlmostEqual(run["reward"], run["validation_metrics"]["accuracy"])
        self.assertTrue(result["best_run"]["metrics"])
        self.assertEqual(len(optimizer.list_experiments()), 3)
        OptimizationResponse.model_validate(result)


if __name__ == "__main__":
    unittest.main()
