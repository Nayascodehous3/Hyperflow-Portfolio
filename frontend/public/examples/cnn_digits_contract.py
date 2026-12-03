"""HyperFlow execution-contract version of the Digits CNN example.

Unlike a standalone script that trains and prints its own test score, this
version exposes the four hooks HyperFlow needs to measure validation and
holdout scores separately and to tune the declared parameters.
"""

import numpy as np
import torch
from sklearn.datasets import load_digits
from sklearn.metrics import accuracy_score, f1_score, precision_score, recall_score
from sklearn.model_selection import train_test_split
from torch import nn
from torch.utils.data import DataLoader, TensorDataset


HYPERFLOW = {
    "model_name": "CNNClassifier (PyTorch)",
    "dataset_name": "Digits",
    "dataset_source": "sklearn",
    "params": {
        "learning_rate": 0.001,
        "epochs": 25,
        "batch_size": 64,
        "channels": 16,
        "random_state": 42,
    },
    "metrics": {
        "accuracy": "max",
        "precision": "max",
        "recall": "max",
        "f1_score": "max",
    },
}


class CNNClassifier(nn.Module):
    def __init__(self, channels=16):
        super().__init__()
        self.features = nn.Sequential(
            nn.Conv2d(1, channels, kernel_size=3, padding=1),
            nn.ReLU(),
            nn.MaxPool2d(2),
            nn.Conv2d(channels, channels * 2, kernel_size=3, padding=1),
            nn.ReLU(),
            nn.AdaptiveAvgPool2d((2, 2)),
        )
        self.output = nn.Linear(channels * 2 * 2 * 2, 10)

    def forward(self, images):
        return self.output(self.features(images).flatten(start_dim=1))


def prepare_data(dataset_path=None):
    """Return deterministic stratified train, validation, refit, and test data."""
    if dataset_path:
        raise ValueError("This example uses sklearn Digits and does not accept a CSV.")

    digits = load_digits()
    features = digits.images.astype(np.float32) / 16.0
    labels = digits.target.astype(np.int64)
    trainval_x, test_x, trainval_y, test_y = train_test_split(
        features, labels, test_size=0.25, stratify=labels, random_state=42
    )
    train_x, validation_x, train_y, validation_y = train_test_split(
        trainval_x, trainval_y, test_size=0.2, stratify=trainval_y, random_state=42
    )
    from joblib import hash as data_hash

    return {
        "content_id": data_hash((features, labels), hash_name="sha1"),
        "train": (train_x, train_y),
        "validation": (validation_x, validation_y),
        "refit": (trainval_x, trainval_y),
        "test": (test_x, test_y),
    }


def create_model(params):
    torch.manual_seed(params["random_state"])
    torch.set_num_threads(1)
    return CNNClassifier(channels=params["channels"])


def train(model, data, params):
    features, labels = data
    dataset = TensorDataset(
        torch.from_numpy(features[:, None, :, :]),
        torch.from_numpy(labels),
    )
    generator = torch.Generator().manual_seed(params["random_state"])
    loader = DataLoader(
        dataset,
        batch_size=params["batch_size"],
        shuffle=True,
        generator=generator,
    )
    optimizer = torch.optim.Adam(model.parameters(), lr=params["learning_rate"])
    for _ in range(params["epochs"]):
        model.train()
        for images, targets in loader:
            optimizer.zero_grad()
            loss = nn.functional.cross_entropy(model(images), targets)
            loss.backward()
            optimizer.step()
    return model


def evaluate(model, data):
    features, labels = data
    model.eval()
    with torch.inference_mode():
        predictions = model(
            torch.from_numpy(features[:, None, :, :])
        ).argmax(dim=1).numpy()
    return {
        "accuracy": float(accuracy_score(labels, predictions)),
        "precision": float(
            precision_score(labels, predictions, average="weighted", zero_division=0)
        ),
        "recall": float(
            recall_score(labels, predictions, average="weighted", zero_division=0)
        ),
        "f1_score": float(
            f1_score(labels, predictions, average="weighted", zero_division=0)
        ),
    }
