"""Prepare comparable validation history for the team recommendation endpoint."""
import json
import math
import os
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError


def finite_scores(scores):
    return {name: value for name, value in (scores or {}).items()
            if type(value) in (int, float) and math.isfinite(value)}


def recommendation_payload(parent, runs):
    metric = parent["primary_metric"]
    direction = parent["directions"].get(metric)
    if metric not in finite_scores(parent["validation_metrics"]) or direction not in ("min", "max"):
        raise ValueError("AI recommendations require a measured score for the selected validation objective.")

    def eligible(run):
        return (metric in finite_scores(run.get("validation_metrics"))
                and run.get("directions", {}).get(metric) == direction)

    candidates = [run for run in runs if eligible(run)]
    if all(run["run_id"] != parent["run_id"] for run in candidates):
        candidates.append(parent)
    best = best_run(candidates, parent)

    def experiment(run):
        return {
            **finite_scores(run.get("ai_validation_metrics")),
            "hyperparameters": {k: v for k, v in run["hyperparameters"].items() if v != "deprecated"},
            "validation_scores": finite_scores(run["validation_metrics"]),
        }

    seen = {json.dumps(experiment(parent), sort_keys=True)}
    unique = []
    for run in [best, *reversed(candidates)]:
        if run["run_id"] == parent["run_id"]:
            continue
        key = json.dumps(experiment(run), sort_keys=True)
        if key not in seen:
            seen.add(key)
            unique.append(run)
        if len(unique) == 19:
            break
    ordered = list(reversed(unique)) + [parent]
    history = [{"run_id": i, **experiment(run)} for i, run in enumerate(ordered, 1)]
    run_codes = {i: run["run_code"] for i, run in enumerate(ordered, 1)}
    name = (f"{parent['model_name']} (primary validation objective: {direction} {metric}; "
            f"selected parent: {parent['run_code']}; historical best: {best['run_code']}; "
            f"run codes: {json.dumps(run_codes)}. Consider trade-offs in secondary validation metrics. "
            "Cite run codes and propose only changed performance settings; preserve seeds and omit deprecated parameters.)")
    return {"model_name": name, "runs": history}, [run["run_id"] for run in ordered]


def request_team(payload, *, default_endpoint="http://127.0.0.1:8000/ai/recommend-hyperparams"):
    endpoint = os.environ.get("HYPERFLOW_TEAM_AI_URL") or default_endpoint
    request = Request(endpoint, data=json.dumps(payload, allow_nan=False).encode(),
                      headers={"Content-Type": "application/json"})
    try:
        with urlopen(request, timeout=120) as response:
            result = json.load(response)
    except HTTPError as exc:
        if exc.code == 422:
            fields = []
            legacy_required = False
            with exc:
                try:
                    detail = json.load(exc).get("detail")
                except (ValueError, AttributeError):
                    detail = None
            if isinstance(detail, list):
                for error in detail:
                    if not isinstance(error, dict):
                        continue
                    location = error.get("loc") or []
                    path = ".".join(str(part) for part in location)
                    fields.append(f"{path}: {error.get('msg', 'Invalid value')}")
                    if (error.get("type") == "missing" and location
                            and location[-1] in {"accuracy", "precision", "recall", "roc_auc"}):
                        legacy_required = True
            elif isinstance(detail, str):
                fields.append(detail)
            message = "Team AI rejected the request (HTTP 422)."
            if fields:
                message += " " + "; ".join(fields)
            if legacy_required:
                message += " The receiving AI service still requires legacy classification fields. Start it from the updated project or check HYPERFLOW_TEAM_AI_URL."
            raise ValueError(message) from exc
        detail = None
        with exc:
            try:
                detail = json.load(exc).get("detail")
            except (ValueError, AttributeError):
                pass
        if isinstance(detail, str) and detail:
            raise ValueError(detail) from exc
        raise ValueError(f"Team AI endpoint returned HTTP {exc.code}. Inspect the team server log.") from exc
    except (URLError, TimeoutError) as exc:
        raise ValueError("Cannot reach team AI. Start the team backend or configure HYPERFLOW_TEAM_AI_URL.") from exc
    return result


def normalize(params, available):
    if not isinstance(params, dict):
        raise ValueError("recommended_params must be an object with one value per setting.")
    resolved = {}
    for name, value in params.items():
        candidates = [name] if name in available else [k for k in available if k.endswith("__" + name)]
        if len(candidates) != 1:
            raise ValueError(f"Unknown or ambiguous parameter {name!r} for this model.")
        if candidates[0] in resolved:
            raise ValueError(f"Duplicate recommendation for {candidates[0]}.")
        resolved[candidates[0]] = value
    return resolved

def best_run(records, reference):
    metric = reference["primary_metric"]
    select = max if reference["directions"][metric] == "max" else min
    return select(records, key=lambda r: r["validation_metrics"][metric], default=None)


def adjustments(params, current):
    resolved = normalize(params, current)
    operational = {"random_state", "seed", "random_seed", "verbose", "verbosity", "logging_level",
                   "copy", "n_jobs", "memory", "transform_input", "warm_start", "store_covariance"}
    return {key: value for key, value in resolved.items()
            if current[key] != value and current[key] != "deprecated" and value != "deprecated"
            and key.split("__")[-1].lower() not in operational}
