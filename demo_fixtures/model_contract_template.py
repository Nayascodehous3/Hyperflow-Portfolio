"""Runnable starter contract for custom scikit-learn models.

Copy this file, then replace prepare_data/create_model/train/evaluate with your
model's own implementation. HyperFlow needs these four functions to evaluate
models it cannot safely infer from plain script syntax. For PyTorch or another
framework, use the same function contract and install that framework in the
backend environment first.
"""

import numpy as np
from sklearn.datasets import load_wine
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, f1_score, precision_score, recall_score
from sklearn.model_selection import train_test_split


HYPERFLOW = {
    "model_name": "LogisticRegression",
    "dataset_name": "Wine",
    "dataset_source": "sklearn",
    "params": {"C": 1.0, "max_iter": 500, "random_state": 42},
    "metrics": {
        "accuracy": "max",
        "precision": "max",
        "recall": "max",
        "f1_score": "max",
    },
}


def prepare_data(dataset_path=None):
    """Return train, validation, refit, and test feature/label pairs."""
    if dataset_path:
        import pandas as pd

        frame = pd.read_csv(dataset_path)
        features = frame.drop(columns=["target"]).to_numpy(dtype=np.float64)
        labels = frame["target"].to_numpy()
    else:
        features, labels = load_wine(return_X_y=True)

    trainval_x, test_x, trainval_y, test_y = train_test_split(
        features, labels, test_size=0.25, stratify=labels, random_state=42
    )
    train_x, validation_x, train_y, validation_y = train_test_split(
        trainval_x, trainval_y, test_size=0.2, stratify=trainval_y, random_state=42
    )
    from joblib import hash as data_hash

    return {
        # A stable whole-dataset fingerprint lets benchmarks match across partitions.
        "content_id": data_hash((features, labels), hash_name="sha1"),
        "train": (train_x, train_y),
        "validation": (validation_x, validation_y),
        "refit": (trainval_x, trainval_y),
        "test": (test_x, test_y),
    }


def create_model(params):
    return LogisticRegression(
        C=params["C"], max_iter=params["max_iter"], random_state=params["random_state"]
    )


def train(model, data, params):
    features, labels = data
    return model.fit(features, labels)


def evaluate(model, data):
    features, labels = data
    predictions = model.predict(features)
    return {
        "accuracy": float(accuracy_score(labels, predictions)),
        "precision": float(precision_score(labels, predictions, average="weighted", zero_division=0)),
        "recall": float(recall_score(labels, predictions, average="weighted", zero_division=0)),
        "f1_score": float(f1_score(labels, predictions, average="weighted", zero_division=0)),
    }
