"""Reproducible Gradient Boosting experiments and a persisted epsilon-greedy bandit."""

import json
import os
import random
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from sklearn.datasets import load_wine
from sklearn.ensemble import GradientBoostingClassifier
from sklearn.metrics import (
    accuracy_score,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
)
from sklearn.model_selection import train_test_split

MODEL_NAME = "GradientBoostingClassifier"
DATASET_NAME = "wine"
POLICY_NAME = "epsilon_greedy_bandit"
DEFAULT_PARAMS: dict[str, Any] = {
    "learning_rate": 0.1,
    "n_estimators": 100,
    "max_depth": 3,
}


def _database_path() -> Path:
    configured = os.getenv("HYPERFLOW_EXPERIMENTS_DB")
    if configured:
        return Path(configured).expanduser().resolve()
    return Path(__file__).resolve().parents[2] / "data" / "experiments.sqlite3"


def _connect() -> sqlite3.Connection:
    path = _database_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(path, timeout=10)
    connection.row_factory = sqlite3.Row
    connection.execute("""
        CREATE TABLE IF NOT EXISTS experiment_runs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            created_at TEXT NOT NULL,
            model_name TEXT NOT NULL,
            dataset_name TEXT NOT NULL,
            status TEXT NOT NULL,
            hyperparameters TEXT NOT NULL,
            metrics TEXT NOT NULL,
            validation_metrics TEXT,
            objective TEXT NOT NULL,
            reward REAL NOT NULL,
            optimizer_strategy TEXT
        )
    """)
    columns = {row["name"] for row in connection.execute("PRAGMA table_info(experiment_runs)")}
    if "validation_metrics" not in columns:
        # Older rows only have holdout metrics. Keep them visible in history,
        # but never use their holdout-derived rewards to steer the bandit.
        connection.execute("ALTER TABLE experiment_runs ADD COLUMN validation_metrics TEXT")
    connection.commit()
    return connection


def _validate_params(params: dict[str, Any] | None) -> dict[str, Any]:
    values = {**DEFAULT_PARAMS, **(params or {})}
    allowed = set(DEFAULT_PARAMS)
    if set(values) - allowed:
        raise ValueError(f"Unsupported hyperparameters: {', '.join(sorted(set(values) - allowed))}")
    learning_rate = float(values["learning_rate"])
    n_estimators = int(values["n_estimators"])
    max_depth = int(values["max_depth"])
    if not 0.001 <= learning_rate <= 1:
        raise ValueError("learning_rate must be between 0.001 and 1")
    if not 1 <= n_estimators <= 500:
        raise ValueError("n_estimators must be between 1 and 500")
    if not 1 <= max_depth <= 8:
        raise ValueError("max_depth must be between 1 and 8")
    return {
        "learning_rate": learning_rate,
        "n_estimators": n_estimators,
        "max_depth": max_depth,
    }


def _split_data():
    X, y = load_wine(return_X_y=True)
    X_development, X_test, y_development, y_test = train_test_split(
        X, y, test_size=0.2, stratify=y, random_state=42
    )
    X_train, X_validation, y_train, y_validation = train_test_split(
        X_development, y_development, test_size=0.25, stratify=y_development, random_state=43
    )
    return X_train, y_train, X_validation, y_validation, X_development, y_development, X_test, y_test


def _measure(model: GradientBoostingClassifier, X, y) -> dict[str, float]:
    prediction = model.predict(X)
    probabilities = model.predict_proba(X)
    return {
        "accuracy": float(accuracy_score(y, prediction)),
        "precision": float(precision_score(y, prediction, average="weighted", zero_division=0)),
        "recall": float(recall_score(y, prediction, average="weighted", zero_division=0)),
        "f1_score": float(f1_score(y, prediction, average="weighted", zero_division=0)),
        "roc_auc": float(roc_auc_score(y, probabilities, multi_class="ovr", average="weighted")),
    }


def _score(params: dict[str, Any], objective: str, strategy: str | None,
           *, evaluate_holdout: bool) -> dict[str, Any]:
    X_train, y_train, X_validation, y_validation, X_development, y_development, X_test, y_test = _split_data()
    model = GradientBoostingClassifier(**params, random_state=42)
    model.fit(X_train, y_train)
    validation_metrics = _measure(model, X_validation, y_validation)
    # Automated candidate trials never inspect the holdout set. Once the
    # validation reward selects a winner, refit that configuration on all
    # development data and evaluate the holdout once.
    metrics: dict[str, float] = {}
    if evaluate_holdout:
        final_model = GradientBoostingClassifier(**params, random_state=42)
        final_model.fit(X_development, y_development)
        metrics = _measure(final_model, X_test, y_test)
    reward = validation_metrics[objective]
    record = {
        "created_at": datetime.now(timezone.utc).isoformat(),
        "model_name": MODEL_NAME,
        "dataset_name": DATASET_NAME,
        "status": "completed",
        "hyperparameters": params,
        "metrics": metrics,
        "validation_metrics": validation_metrics,
        "objective": objective,
        "reward": reward,
        "optimizer_strategy": strategy,
    }
    connection = _connect()
    try:
        cursor = connection.execute(
            "INSERT INTO experiment_runs (created_at, model_name, dataset_name, status, hyperparameters, metrics, validation_metrics, objective, reward, optimizer_strategy) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                record["created_at"], MODEL_NAME, DATASET_NAME, "completed",
                json.dumps(params, sort_keys=True), json.dumps(metrics), json.dumps(validation_metrics), objective,
                reward, strategy,
            ),
        )
        record["id"] = str(cursor.lastrowid)
        connection.commit()
    finally:
        connection.close()
    return record


def _decode_row(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "id": str(row["id"]),
        "created_at": row["created_at"],
        "model_name": row["model_name"],
        "dataset_name": row["dataset_name"],
        "status": row["status"],
        "hyperparameters": json.loads(row["hyperparameters"]),
        "metrics": json.loads(row["metrics"]),
        "validation_metrics": json.loads(row["validation_metrics"]) if row["validation_metrics"] else {},
        "objective": row["objective"],
        "reward": row["reward"],
        "optimizer_strategy": row["optimizer_strategy"],
    }


def list_experiments(limit: int = 200) -> list[dict[str, Any]]:
    connection = _connect()
    try:
        rows = connection.execute(
            "SELECT * FROM experiment_runs ORDER BY id DESC LIMIT ?", (limit,)
        ).fetchall()
        return [_decode_row(row) for row in rows]
    finally:
        connection.close()


def run_experiment(params: dict[str, Any] | None, objective: str = "accuracy") -> dict[str, Any]:
    return _score(_validate_params(params), objective, None, evaluate_holdout=True)


def _candidate_pool(suggested_params: dict[str, Any] | None) -> list[dict[str, Any]]:
    candidates = [
        {"learning_rate": lr, "n_estimators": estimators, "max_depth": depth}
        for lr in (0.03, 0.05, 0.1)
        for estimators in (50, 100, 200)
        for depth in (1, 2, 3)
    ]
    if suggested_params:
        try:
            suggestion = _validate_params(suggested_params)
            if suggestion not in candidates:
                candidates.append(suggestion)
        except (TypeError, ValueError):
            # Ignore malformed LLM proposals; the normal safe search space remains available.
            pass
    return candidates


def optimize(
    trials: int,
    objective: str,
    exploration_rate: float,
    suggested_params: dict[str, Any] | None = None,
) -> dict[str, Any]:
    llm_seed = None
    if suggested_params:
        try:
            llm_seed = _validate_params(suggested_params)
        except (TypeError, ValueError):
            llm_seed = None
    candidates = _candidate_pool(llm_seed)
    history = list_experiments(limit=1000)
    llm_seed_pending = llm_seed is not None
    rewards: dict[str, list[float]] = {}
    for run in history:
        validation_metrics = run.get("validation_metrics") or {}
        if run["objective"] != objective or objective not in validation_metrics:
            continue
        key = json.dumps(run["hyperparameters"], sort_keys=True)
        # Recompute from the persisted validation metric instead of trusting
        # historical reward values, which were holdout-based before migration.
        rewards.setdefault(key, []).append(float(validation_metrics[objective]))

    new_runs = []
    for _ in range(trials):
        available = [(candidate, json.dumps(candidate, sort_keys=True)) for candidate in candidates]
        untried = [(candidate, key) for candidate, key in available if key not in rewards]
        if llm_seed and llm_seed_pending:
            selected = llm_seed
            strategy = "llm_seed"
            llm_seed_pending = False
        elif random.random() < exploration_rate or not rewards:
            if untried:
                selected, _ = random.choice(untried)
            else:
                selected, _ = random.choice(available)
            strategy = "explore"
        else:
            means = {
                key: sum(values) / len(values)
                for key, values in rewards.items()
            }
            best_key = max(means, key=means.get)
            selected = json.loads(best_key)
            strategy = "exploit"

        result = _score(selected, objective, strategy, evaluate_holdout=False)
        new_runs.append(result)
        key = json.dumps(selected, sort_keys=True)
        rewards.setdefault(key, []).append(float(result["reward"]))

    best_run = max(new_runs, key=lambda run: run["reward"])
    best_run["metrics"] = _evaluate_selected_holdout(best_run["hyperparameters"])
    connection = _connect()
    try:
        connection.execute("UPDATE experiment_runs SET metrics=? WHERE id=?",
                           (json.dumps(best_run["metrics"]), int(best_run["id"])))
        connection.commit()
    finally:
        connection.close()
    return {
        "runs": new_runs,
        "best_run": best_run,
        "objective": objective,
        "policy": POLICY_NAME,
        "exploration_rate": exploration_rate,
        "trials_completed": len(new_runs),
    }


def _evaluate_selected_holdout(params: dict[str, Any]) -> dict[str, float]:
    _, _, _, _, X_development, y_development, X_test, y_test = _split_data()
    model = GradientBoostingClassifier(**params, random_state=42)
    model.fit(X_development, y_development)
    return _measure(model, X_test, y_test)
