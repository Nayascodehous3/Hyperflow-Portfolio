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


def automatic_hooks(entry, root, uploaded_csv=None):
    from sklearn import datasets, metrics
    from sklearn.base import clone
    from sklearn.model_selection import train_test_split
    spec = entry["recipe"]
    estimator = prototype(spec)

    def prepare_data():
        data = spec["dataset"]
        if "csv" in data:
            import pandas as pd
            frame = pd.read_csv(uploaded_csv or workspace_file(root, data["csv"]))
            x, y = frame.drop(columns=[data["target"]]), frame[data["target"]]
        else:
            x, y = getattr(datasets, data["loader"].split(".")[-1])(return_X_y=True)
        from joblib import hash as data_hash
        content_id = data_hash((x, y), hash_name="sha1")
        a, b, c, d = train_test_split(x, y, stratify=y if spec["stratify"] else None, **spec["split"])
        options = {"test_size": 0.25, "shuffle": spec["split"].get("shuffle", True),
                   "random_state": spec["split"].get("random_state")}
        train, val, labels, targets = train_test_split(a, c, stratify=c if spec["stratify"] else None, **options)
        return {"content_id": content_id, "train": (train, labels), "validation": (val, targets), "refit": (a, c), "test": (b, d)}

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
