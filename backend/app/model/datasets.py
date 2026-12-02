"""Resolve optional CSV inputs without exposing a client-supplied filesystem path."""
import base64
import hashlib
import json
import re

LIMIT = 2 * 1024 * 1024


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, allow_nan=False).encode()).hexdigest()


def dataset_scope(evaluation_scope, info, target):
    return digest([evaluation_scope, info["source"], info["id"], target])


def validate_filename(name):
    if (not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_. -]{0,115}\.csv", name, re.IGNORECASE)
            or name.split(".")[0].rstrip().upper() in {"CON", "PRN", "AUX", "NUL",
                *(f"COM{i}" for i in range(1, 10)), *(f"LPT{i}" for i in range(1, 10))}):
        raise ValueError("Choose a plain CSV filename without path components.")


def decode_upload(upload):
    name = upload["filename"]
    validate_filename(name)
    encoded = upload["base64"]
    if len(encoded) > 4 * ((LIMIT + 2) // 3):
        raise ValueError("CSV uploads are limited to 2 MiB.")
    data = base64.b64decode(encoded, validate=True)
    if not 0 < len(data) <= LIMIT or b"\x00" in data:
        raise ValueError("Choose a nonempty UTF-8 CSV up to 2 MiB.")
    data.decode("utf-8-sig")
    return {"name": name, "source": "upload", "id": hashlib.sha256(data).hexdigest()}, data


def script_dataset(entry, prepared_hash):
    spec = entry.get("recipe", {}).get("dataset", {})
    if "loader" in spec:
        return {"name": spec["loader"].split(".")[-1].removeprefix("load_"), "source": "sklearn", "id": spec["loader"]}
    if "csv" in spec:
        return {"name": spec["csv"], "source": "workspace CSV", "id": prepared_hash}
    return {"name": "Unidentified dataset", "source": "custom contract", "id": prepared_hash}


def benchmark_identity(entry, dataset, source_digest):
    """Identify a model and dataset independently of its evaluation partitions."""
    kind, identifier = dataset.get("source"), dataset.get("id")
    if not identifier:
        return None
    if entry.get("mode") == "contract":
        # The contract label is generic. Its source identifies the custom model.
        if kind not in ("upload", "identified contract dataset") or not source_digest:
            return None
        return ["contract", source_digest, kind, identifier]
    recipe = entry.get("recipe") or {}
    if not recipe or not entry.get("label") or kind not in ("sklearn", "workspace CSV", "upload"):
        return None
    return [entry["label"], recipe.get("task"), kind, identifier, recipe["dataset"].get("target")]
