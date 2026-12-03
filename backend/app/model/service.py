"""Independent entry point. All file paths resolve beneath the configured local project root."""
import inspect
import math
import time
import uuid
from datetime import datetime, timezone
from importlib.metadata import version
from pathlib import Path
from tempfile import TemporaryDirectory

from . import ai_adapter
from .analysis import analyze
from .datasets import benchmark_identity, dataset_scope, decode_upload, digest, script_dataset, validate_filename
from .execution import automatic_hooks, check_plan, custom_hooks, describe, measure, workspace_file
from .history import History
from .schemas import DatasetSplit


def compare(before, after, directions):
    differences = {}
    outcomes = set()
    for key, direction in directions.items():
        delta = after[key] - before[key]
        same = math.isclose(after[key], before[key], rel_tol=1e-6, abs_tol=1e-6)
        better = delta > 0 if direction == "max" else delta < 0
        outcome = "Unchanged" if same else "Improved" if better else "Regressed"
        differences[key] = {"before": before[key], "after": after[key], "delta": delta, "outcome": outcome}
        if not same:
            outcomes.add(outcome)
    classification = "Mixed" if len(outcomes) == 2 else next(iter(outcomes), "Unchanged")
    return {"classification": classification, "metrics": differences}


def benchmarks(scores, directions, thresholds):
    unknown = thresholds.keys() - scores.keys()
    if unknown:
        raise ValueError(f"Unknown benchmark metrics: {sorted(unknown)}")
    results = {}
    for name, threshold in thresholds.items():
        if type(threshold) not in (int, float) or not math.isfinite(threshold):
            raise ValueError("Benchmark thresholds must be finite numbers.")
        passed = scores[name] >= threshold if directions[name] == "max" else scores[name] <= threshold
        results[name] = {"threshold": threshold, "actual": scores[name], "passed": passed}
    return results


def with_ai_scores(hooks, entry):
    """Collect optional classification diagnostics on the fitted validation model."""
    evaluate = hooks.evaluate
    measured = {}
    if entry.get("recipe", {}).get("task") != "classifier":
        return measured, evaluate

    def capture(model, data):
        import numpy as np
        from sklearn.metrics import accuracy_score, precision_score, recall_score, roc_auc_score

        scores = evaluate(model, data)
        x, y = data
        preds = model.predict(x)
        measured.update(accuracy=float(accuracy_score(y, preds)),
                        precision=float(precision_score(y, preds, average="weighted", zero_division=0)),
                        recall=float(recall_score(y, preds, average="weighted", zero_division=0)))
        classes = model.classes_
        if len(classes) < 2 or not np.array_equal(np.unique(y), classes):
            return scores
        try:
            if callable(getattr(model, "predict_proba", None)):
                probs = model.predict_proba(x)
                auc = (roc_auc_score(y, probs[:, 1]) if len(classes) == 2 else
                       roc_auc_score(y, probs, labels=classes, multi_class="ovr", average="weighted"))
            elif len(classes) == 2 and callable(getattr(model, "decision_function", None)):
                auc = roc_auc_score(y, model.decision_function(x))
            else:
                return scores
        except (TypeError, ValueError, AttributeError, NotImplementedError):
            return scores
        if math.isfinite(auc):
            measured["roc_auc"] = float(auc)
        return scores

    hooks.evaluate = capture
    return measured, evaluate


def identify(entry, data, source):
    from joblib import hash as data_hash
    recipe = entry.get("recipe", {})
    dataset = data_hash((data["refit"], data["test"]), hash_name="sha1")
    spec = {"model": entry["label"], "steps": recipe.get("steps", [])[:-1],
            "pipeline": recipe.get("pipeline"), "metrics": entry["metrics"], "options": recipe.get("metrics"),
            "split": recipe.get("split"), "data": dataset, "inner": data_hash((data["train"], data["validation"])),
            "sklearn": version("scikit-learn") if recipe else None}
    if entry["mode"] == "automatic" and data.get("dataset_split", {}).get("source") == "custom":
        spec["split_override"] = data["dataset_split"]["percentages"]
    if entry["mode"] == "contract":
        spec["implementation"] = source
    return dataset, digest(spec)


def view(store, run, metric=None):
    history = store.comparable(run)
    if not any(item["run_id"] == run["run_id"] for item in history):
        raise ValueError("This experiment was removed. Refresh history.")
    index = next(i for i, item in enumerate(history) if item["run_id"] == run["run_id"])
    metric = run["primary_metric"] if metric is None else metric
    if metric not in run["validation_metrics"] or run["directions"].get(metric) not in ("min", "max"):
        raise ValueError("Choose a measured validation metric for this experiment.")
    reference = {**run, "primary_metric": metric}
    previous = ai_adapter.best_run(history[:index], reference)
    best = ai_adapter.best_run(history[:index+1], reference)
    parent = store.run(run["parent_run_id"]) if run["parent_run_id"] else None
    comparison = None
    if parent and store.group(parent) == store.group(run):
        comparison = {k: compare(parent[k], run[k], run["directions"]) for k in ("validation_metrics", "test_metrics")}
    baseline = parent or run
    while baseline["parent_run_id"]:
        baseline = store.run(baseline["parent_run_id"])
    previous_comparison = compare(previous["validation_metrics"], run["validation_metrics"], run["directions"]) if previous else None
    group = store.group(run)
    lineage_scores = {
        item["run_id"]: item["validation_metrics"].get(metric) if store.group(item) == group else None
        for item in (baseline, parent, run, previous, best) if item
    }
    return {"comparison_metric": metric, "lineage_scores": lineage_scores, "baseline_run_id": baseline["run_id"], "previous_best_run_id": previous["run_id"] if previous else None,
            "primary_vs_previous_best": previous_comparison["metrics"][metric]["outcome"] if previous else None,
            "previous_best_validation": previous_comparison, "previous_run": parent, "new_run": run, "ai_response": run["ai_response"],
            "comparison": comparison, "best_run": best}


def summarize(result):
    """Compact public view; full records remain available through history."""
    run = result["new_run"]
    parent = result["previous_run"]
    response = run["ai_response"]
    summary = {"comparison_metric": result["comparison_metric"], "lineage_scores": result["lineage_scores"], "run_id": run["run_id"], "model_name": run["model_name"],
               "primary_metric": run["primary_metric"], "source": run["source"],
               "parent_run_id": run["parent_run_id"],
               "baseline_run_id": result["baseline_run_id"], "previous_best_run_id": result["previous_best_run_id"],
               "previous_best_validation": result["previous_best_validation"],
               "primary_vs_previous_best": result["primary_vs_previous_best"],
               "best_run_id": result["best_run"]["run_id"],
               "duration_seconds": run["duration_seconds"], "benchmarks": run["benchmarks"]}
    if "dataset_split" in run:
        summary["dataset_split"] = run["dataset_split"]
    if parent:
        summary["parameter_changes"] = {k: {"before": parent["hyperparameters"].get(k), "after": v}
                                        for k, v in run["hyperparameters"].items()
                                        if v != parent["hyperparameters"].get(k)}
        summary["comparison"] = result["comparison"]
    else:
        summary.update(hyperparameters=run["hyperparameters"], validation_metrics=run["validation_metrics"],
                       test_metrics=run["test_metrics"])
    if response:
        summary["ai_response"] = {k: response[k] for k in ("proposal_id", "reasoning", "expected_impact")}
        if response["recommended_params"] != response["resolved_params"]:
            summary["ai_response"]["recommended_params"] = response["recommended_params"]
        if response["resolved_params"] != response.get("applied_params"):
            summary["ai_response"]["resolved_params"] = response["resolved_params"]
    return summary


def dispatch(req, root, db=None, provider=None, progress=None):
    root = Path(root).resolve()
    action = req["action"]
    if action in ("recommend", "history"):
        store = History(db)
        parent = store.run(req["parent_run_id"])
        records = store.comparable(parent)
        if action == "history":
            return {"runs": records, "best_run": ai_adapter.best_run(records, parent)}
        payload, ids = ai_adapter.recommendation_payload(parent, records)
        if req.get("approved") is not True:
            return {"provider_payload": payload, "source_run_ids": ids}
        raw = (provider or ai_adapter.request_team)(payload)
        fixed = ai_adapter.adjustments(raw["recommended_params"], parent["hyperparameters"])
        if parent.get("validation_entry"):
            check_plan(parent["validation_entry"], {"fixed": {**parent.get("model_overrides", {}), **fixed},
                                                     "metric": parent["primary_metric"]})
        result = {"proposal_id": uuid.uuid4().hex, "parent_run_id": parent["run_id"], "source_run_ids": ids,
                  "recommended_params": raw["recommended_params"], "resolved_params": fixed,
                  "reasoning": raw["reasoning"], "expected_impact": raw["expected_impact"],
                  "demo_mode": raw.get("demo_mode", False), "provider": raw.get("provider"),
                  "policy_context": payload["policy_context"]}
        store.save_proposal(result)
        return result

    if ("file" in req) == ("source" in req):
        raise ValueError("Supply exactly one of file or source.")
    path = workspace_file(root, req["file"]) if "file" in req else None
    source = path.read_text(encoding="utf-8-sig") if path else req["source"]
    if not isinstance(source, str) or len(source.encode()) > 1048576:
        raise ValueError("Supply up to 1 MiB of Python source.")
    if progress and action in ("baseline", "evaluate"):
        progress({"phase": "Analyzing model script"})
    report = analyze(source)
    for i, entry in enumerate(report["models"]):
        try:
            report["models"][i] = describe(entry)
        except (ValueError, TypeError, ImportError) as exc:
            entry.update(mode="inspect", reason=str(exc))
    report["source_digest"] = digest(source)
    if action == "analyze":
        return report
    preview_split = action == "split-preview"
    if not preview_split and (action not in ("baseline", "evaluate") or req.get("approved") is not True):
        raise ValueError("Baseline or evaluate requires approved=true.")
    if req.get("source_digest", digest(source)) != digest(source):
        raise ValueError("Source changed since review.")
    choices = [e for e in report["models"] if e["mode"] in ("automatic", "contract")]
    if "model_id" in req:
        choices = [e for e in choices if e["id"] == req["model_id"]]
    if len(choices) != 1:
        raise ValueError("Select exactly one executable model_id from analyze; unresolved scripts require a contract.")
    entry = choices[0]
    if progress and not preview_split:
        progress({"phase": "Preparing dataset and evaluation splits",
                  "model_name": entry["label"]})
    override = req.get("split_override")
    if override is not None:
        override = DatasetSplit.model_validate(override).model_dump()
    if entry["mode"] == "contract":
        if override is not None:
            raise ValueError("Custom execution contracts control their own dataset splitting.")
        if preview_split:
            return {"source": "contract"}
    with TemporaryDirectory() as temp:
        store = None if preview_split else History(db)
        parent = store.run(req["parent_run_id"]) if action == "evaluate" else None
        if parent and parent.get("source_digest") != digest(source):
            raise ValueError("Parent model, dataset, splits or evaluation configuration differs.")
        if parent:
            saved_override = (parent.get("dataset_split") or {}).get("percentages")
            if override is not None and override != saved_override:
                raise ValueError("Reruns inherit their parent's dataset split. Start a new experiment to change it.")
            override = saved_override
            if override is not None and entry["mode"] != "automatic":
                raise ValueError("The saved split requires automatic model execution.")
        if parent and entry["mode"] == "automatic":
            saved_metrics = (parent.get("validation_entry") or {}).get("recipe", {}).get("metrics")
            if saved_metrics and all(entry["recipe"]["metrics"].get(name) == options
                                      for name, options in saved_metrics.items()):
                # Resume the exact evaluation recipe of a saved run, including
                # runs predating inferred standard metrics.
                entry = {**entry, "recipe": {**entry["recipe"], "metrics": saved_metrics},
                         "metrics": {name: entry["metrics"][name] for name in saved_metrics}}
        info, blob = None, None
        if req.get("upload"):
            if parent:
                raise ValueError("Reruns inherit their saved dataset.")
            info, blob = decode_upload(req["upload"])
        elif parent and parent.get("dataset", {}).get("source") == "upload":
            info = parent["dataset"]
            blob = store.dataset_bytes(info["id"])
            # Revalidate the persisted name before using it as a worker filename.
            validate_filename(info["name"])
        uploaded = None
        if info:
            filename = "uploaded.csv"
            if entry["mode"] == "automatic":
                filename = entry["recipe"]["dataset"].get("csv")
                if filename not in ("uploaded.csv", info["name"]):
                    raise ValueError("Read uploaded.csv or the exact uploaded filename in your CSV script.")
            uploaded = Path(temp) / filename
            uploaded.write_bytes(blob)
        if entry["mode"] == "contract":
            if req.get("trust_contract") is not True:
                raise ValueError("This executes user code. Set trust_contract=true only for trusted local code.")
            if path is None:
                path = Path(temp)/"contract.py"
                path.write_text(source, encoding="utf-8")
            hooks = custom_hooks(path)
            if uploaded:
                try:
                    inspect.signature(hooks.prepare_data).bind(dataset_path=str(uploaded))
                except TypeError as exc:
                    raise ValueError("For uploaded CSVs the contract must accept prepare_data(dataset_path=...).") from exc
                data = hooks.prepare_data(dataset_path=str(uploaded))
            else:
                data = hooks.prepare_data()
        else:
            hooks = automatic_hooks(entry, root, uploaded, override)
            data = hooks.prepare_data()
        if progress and not preview_split:
            progress({"phase": "Dataset ready; preparing model training",
                      "model_name": entry["label"], "dataset_name": info["name"] if info else None})
        split_metadata = data.get("dataset_split") if entry["mode"] == "automatic" else {"source": "contract"}
        prepared, evaluation_scope = identify(entry, data, digest(source))
        info = info or script_dataset(entry, data.get("content_id", prepared))
        recipe_dataset = entry.get("recipe", {}).get("dataset", {})
        scope = dataset_scope(evaluation_scope, info, recipe_dataset.get("target"))
        if preview_split:
            return {**split_metadata, "scope": scope}
        legacy_lineage = False
        if parent:
            parent_group = store.group(parent)
            group = (scope,)
            if parent_group[0] == "legacy" and parent["scope"] == evaluation_scope:
                # Replaying the old prepared partitions proves the legacy input.
                legacy_lineage = True
                scope = evaluation_scope
                group = store.legacy_group(scope, entry)
            legacy_dataset_mismatch = not parent.get("dataset") and parent.get("dataset_id") != prepared
            if parent_group != group or legacy_dataset_mismatch:
                raise ValueError("Parent model, dataset, splits or evaluation configuration differs.")
        proposal = store.proposal(req["proposal_id"]) if req.get("proposal_id") else None
        if proposal and (not parent or proposal["parent_run_id"] != parent["run_id"]):
            raise ValueError("Recommendation belongs to another parent.")
        if action == "baseline" and ("params" in req or "proposal_id" in req):
            raise ValueError("A baseline uses the submitted source configuration.")
        if "search_space" in req:
            raise ValueError("Supply one fixed value per adjustment.")
        overrides = ai_adapter.normalize(req.get("params", proposal["resolved_params"] if proposal else {}),
                                         entry["params"])
        if parent:
            clean = ai_adapter.adjustments(overrides, parent["hyperparameters"])
            if clean != {k:v for k,v in overrides.items() if parent["hyperparameters"][k] != v}:
                raise ValueError("Seed, deprecated or operational settings cannot change during tuning.")
            overrides = clean
        active = {**(parent["hyperparameters"] if parent else entry["params"]), **overrides}
        # Replay the original prototype for opaque defaults; only set actual differences.
        applied = {k:v for k,v in active.items() if v != entry["params"].get(k)}
        metric = req.get("metric", parent["primary_metric"] if parent else next(iter(entry["metrics"])))
        check_plan(entry, {"fixed": applied, "metric": metric})
        params = active if entry["mode"] == "contract" else applied
        started = time.monotonic()
        ai_scores, evaluate = with_ai_scores(hooks, entry)
        if progress:
            progress({"phase": "Training model and scoring validation split"})
        val = measure(hooks, entry, data, params, "train", "validation")
        if progress:
            progress({"phase": "Validation scores measured; refitting for holdout",
                      "validation_metrics": val})
        hooks.evaluate = evaluate
        if progress:
            progress({"phase": "Refitting model and scoring holdout split"})
        test = measure(hooks, entry, data, params, "refit", "test")
        if progress:
            progress({"phase": "Holdout scores measured; saving run",
                      "test_metrics": test})
        if proposal:
            proposal = {**proposal, "applied_params": overrides}
        rid = uuid.uuid4().hex
        record = {"run_id": rid, "run_code": "run_"+rid[:12], "timestamp": datetime.now(timezone.utc).isoformat(),
                  "model_key": entry["label"], "model_name": entry["label"], "dataset": info, "dataset_id": info["id"], "scope": scope,
                  "source": "AI_RERUN" if proposal else "MANUAL" if parent else "BASELINE",
                  "validation_entry": entry, "model_overrides": applied,
                  "legacy_lineage": legacy_lineage,
                  "source_digest": digest(source), "hyperparameters": active, "primary_metric": metric,
                  "directions": entry["metrics"], "validation_metrics": val, "test_metrics": test,
                  "ai_validation_metrics": ai_scores or None, "ai_response": proposal,
                  "parent_run_id": parent["run_id"] if parent else None,
                  "proposal_id": proposal["proposal_id"] if proposal else None,
                  "benchmarks": benchmarks(test, entry["metrics"], req.get("benchmarks", {})),
                  "duration_seconds": round(time.monotonic()-started, 4)}
        benchmark_dataset = info
        if entry["mode"] == "contract" and info["source"] != "upload" and data.get("content_id"):
            benchmark_dataset = {"source": "identified contract dataset", "id": data["content_id"]}
        record["benchmark_identity"] = benchmark_identity(entry, benchmark_dataset, digest(source))
        record["dataset_split"] = split_metadata
        record["script_source"] = source
        result = view(store, store.save(record, blob))
        if progress:
            progress({"phase": "Training run complete",
                      "validation_metrics": val, "test_metrics": test,
                      "model_name": entry["label"], "dataset_name": info["name"] if info else None})
        return result
