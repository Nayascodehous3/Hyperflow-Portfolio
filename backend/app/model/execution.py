"""Adapters for reviewed source recipes and explicit user-owned training contracts."""
import json
import math
import runpy
import sys
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace

from .analysis import catalog


def public_params(estimator):
    values = {}
    for name, value in estimator.get_params(deep=True).items():
        try:
            json.dumps(value, allow_nan=False)
        except (TypeError, ValueError):
            continue
        values[name] = value
    return values


def prototype(recipe):
    from sklearn.pipeline import make_pipeline
    steps = [catalog()[step["class"]][0](**step["params"]) for step in recipe["steps"]]
    return make_pipeline(*steps) if recipe["pipeline"] else steps[0]


def describe(entry):
    if entry["mode"] == "automatic":
        model = prototype(entry["recipe"])
        return {**entry, "params": public_params(model)}
    return entry


def workspace_file(root, filename):
    root = Path(root).resolve(strict=True)
    requested = root / filename
    if not requested.is_relative_to(root) or ".." in requested.relative_to(root).parts:
        raise ValueError("Select a path inside the workspace.")
    path = requested.resolve(strict=True)
    if not path.is_relative_to(root) or not path.is_file():
        raise ValueError("Select a file inside the workspace.")
    return path


def split_counts(total, percentages):
    # Allocate complete samples by largest remainder, keeping ties deterministic.
    keys = ("train", "validation", "test")
    amounts = {key: total * percentages[key] / sum(percentages.values()) for key in keys}
    counts = {key: math.floor(amounts[key]) for key in keys}
    priority = sorted(keys, key=lambda key: amounts[key] - counts[key], reverse=True)
    for key in priority[:total - sum(counts.values())]:
        counts[key] += 1
    if min(counts.values()) < 1:
        raise ValueError("Dataset is too small for these percentages to give every partition a sample.")
    return counts


def partition_data(x, y, spec, override=None):
    from sklearn.model_selection import train_test_split

    outer = spec["split"]
    shuffled = outer.get("shuffle", True)
    stratified = spec["stratify"]
    inner = {"test_size": 0.25, "shuffle": shuffled, "random_state": outer.get("random_state")}
    if override is not None:
        counts = split_counts(len(y), override)
        if "r2_score" in spec.get("metrics", {}) and min(counts["validation"], counts["test"]) < 2:
            raise ValueError("R-squared requires at least two samples in each evaluation partition.")
        stratified = shuffled and spec["task"] == "classifier"
        outer = {**inner, "test_size": counts["test"]}
        inner = {**inner, "test_size": counts["validation"]}

    try:
        pool, test, pool_labels, test_labels = train_test_split(x, y, stratify=y if stratified else None, **outer)
        train, val, labels, targets = train_test_split(pool, pool_labels,
                                                       stratify=pool_labels if stratified else None, **inner)
    except ValueError as exc:
        raise ValueError(f"Dataset split is not possible: {exc}") from exc
    if override is not None and stratified:
        classes = set(y)
        if any(set(part) != classes for part in (labels, targets, test_labels)):
            raise ValueError("These percentages leave a class missing from a partition. Increase the smallest partition or add more samples for rare classes.")
    counts = {"train": len(labels), "validation": len(targets), "test": len(test_labels)}
    metadata = {"source": "script" if override is None else "custom", "counts": counts, "total": len(y)}
    if override is not None:
        metadata["percentages"] = override
    return {"train": (train, labels), "validation": (val, targets), "refit": (pool, pool_labels),
            "test": (test, test_labels), "dataset_split": metadata}


def automatic_dataset(entry, root, uploaded_csv=None):
    from sklearn import datasets

    data = entry["recipe"]["dataset"]
    if "csv" in data:
        import pandas as pd
        frame = pd.read_csv(uploaded_csv or workspace_file(root, data["csv"]))
        return frame.drop(columns=[data["target"]]), frame[data["target"]]
    return getattr(datasets, data["loader"].split(".")[-1])(return_X_y=True)


def dataset_content(x, y):
    from joblib import hash as data_hash
    return data_hash((x, y), hash_name="sha1")


def automatic_hooks(entry, root, uploaded_csv=None, split_override=None):
    from sklearn import metrics
    from sklearn.base import clone
    spec = entry["recipe"]
    estimator = prototype(spec)

    def prepare_data():
        x, y = automatic_dataset(entry, root, uploaded_csv)
        return {"content_id": dataset_content(x, y), **partition_data(x, y, spec, split_override)}

    def evaluate(model, split):
        predictions = model.predict(split[0])
        return {name: getattr(metrics, name)(split[1], predictions, **options)
                for name, options in spec["metrics"].items()}

    return SimpleNamespace(prepare_data=prepare_data, create_model=lambda p: clone(estimator).set_params(**p),
                           train=lambda model, data, params: model.fit(*data), evaluate=evaluate)


def custom_hooks(path):
    # Called only by the separately approved execution action in a disposable worker.
    sys.path.insert(0, str(path.parent))
    namespace = runpy.run_path(str(path), run_name="hyperflow_user_contract")
    return SimpleNamespace(**{key: namespace[key] for key in
                              ("prepare_data", "create_model", "train", "evaluate", "cleanup", "validate")
                              if key in namespace})


def check_plan(entry, plan):
    """Validate a single hyperparameter configuration before training."""
    if not isinstance(plan, dict) or set(plan) - {"fixed", "metric"}:
        raise ValueError("Plan fields must be fixed and metric.")
    fixed = plan.get("fixed", {})
    if not isinstance(fixed, dict):
        raise ValueError("Fixed parameters must be a JSON object.")
    unknown = fixed.keys() - entry["params"].keys()
    if unknown:
        raise ValueError(f"Unknown hyperparameters: {sorted(unknown)}")
    if plan.get("metric") not in entry["metrics"]:
        raise ValueError(f"Choose one of the script's metrics: {list(entry['metrics'])}")
    json.dumps(plan, allow_nan=False)

    if entry["mode"] == "automatic":
        model = prototype(entry["recipe"]).set_params(**fixed)
        for item in (model, *model.get_params(deep=True).values()):
            if hasattr(item, "_parameter_constraints") and hasattr(item, "_validate_params"):
                item._validate_params()


def measure(hooks, entry, data, params, train_key, eval_key):
    params = deepcopy(params)
    if hasattr(hooks, "validate"):
        hooks.validate(params)
    model = hooks.create_model(params)
    try:
        # Contract payloads may include mutable framework state. Each call owns its copies.
        train_data = deepcopy(data[train_key])
        eval_data = deepcopy(data[eval_key])
        trained = hooks.train(model, train_data, params)
        scores = hooks.evaluate(model if trained is None else trained, eval_data)
        if not isinstance(scores, dict) or not entry["metrics"].keys() <= scores.keys():
            raise ValueError("evaluate() must return each declared metric.")
        result = {name: float(scores[name]) for name in entry["metrics"]}
        if not all(math.isfinite(v) for v in result.values()):
            raise ValueError("Evaluation returned a non-finite metric.")
        return result
    finally:
        if hasattr(hooks, "cleanup"):
            hooks.cleanup(model)
