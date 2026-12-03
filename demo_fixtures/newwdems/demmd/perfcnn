"""A well-trained PyTorch CNN on Digits, runnable as a HyperFlow contract.

Run with Python directly for a one-off JSON score. In HyperFlow, analyze this
file, approve local execution, and run it to save comparable validation/test
metrics. PyTorch must be installed in the backend environment.
"""

import hashlib
import json
import math

import numpy as np
import torch
from sklearn.datasets import load_digits
from sklearn.metrics import accuracy_score, f1_score, precision_score, recall_score
from sklearn.model_selection import train_test_split
from torch import nn
from torch.utils.data import DataLoader, TensorDataset


HYPERFLOW = {
    "model_name": "CNNClassifier (well-trained)",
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
    def __init__(self, channels: int = 12):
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


def validate(params):
    """Reject settings that are invalid or too costly for this small demo."""
    learning_rate = params["learning_rate"]
    epochs = params["epochs"]
    batch_size = params["batch_size"]
    channels = params["channels"]
    if not isinstance(learning_rate, (int, float)) or not math.isfinite(learning_rate) or not 1e-5 <= learning_rate <= 0.1:
        raise ValueError("learning_rate must be between 0.00001 and 0.1")
    if type(epochs) is not int or not 1 <= epochs <= 100:
        raise ValueError("epochs must be an integer from 1 to 100")
    if type(batch_size) is not int or batch_size not in (16, 32, 64, 128, 256):
        raise ValueError("batch_size must be one of 16, 32, 64, 128, or 256")
    if type(channels) is not int or channels not in (8, 12, 16, 24, 32):
        raise ValueError("channels must be one of 8, 12, 16, 24, or 32")


def prepare_data(dataset_path=None):
    """Return fixed, stratified train/validation/refit/test partitions."""
    if dataset_path:
        raise ValueError("This demo uses sklearn Digits and does not accept an uploaded CSV.")
    digits = load_digits()
    features = digits.images.astype(np.float32) / 16.0
    labels = digits.target.astype(np.int64)
    content_id = hashlib.sha256(features.tobytes() + labels.tobytes()).hexdigest()

    trainval_x, test_x, trainval_y, test_y = train_test_split(
        features, labels, test_size=0.25, stratify=labels, random_state=42
    )
    train_x, validation_x, train_y, validation_y = train_test_split(
        trainval_x, trainval_y, test_size=0.2, stratify=trainval_y, random_state=42
    )
    return {
        "content_id": content_id,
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
    loader = DataLoader(dataset, batch_size=params["batch_size"], shuffle=True, generator=generator)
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
        predictions = model(torch.from_numpy(features[:, None, :, :])).argmax(dim=1).numpy()
    return {
        "accuracy": float(accuracy_score(labels, predictions)),
        "precision": float(precision_score(labels, predictions, average="weighted", zero_division=0)),
        "recall": float(recall_score(labels, predictions, average="weighted", zero_division=0)),
        "f1_score": float(f1_score(labels, predictions, average="weighted", zero_division=0)),
    }


def run_standalone():
    """Allow running this fixture directly outside HyperFlow too."""
    validate(HYPERFLOW["params"])
    data = prepare_data()
    model = train(create_model(HYPERFLOW["params"]), data["train"], HYPERFLOW["params"])
    scores = evaluate(model, data["test"])
    print(json.dumps({
        "tier": "perfect",
        "model": "CNNClassifier (PyTorch)",
        "dataset": "digits",
        **{name: round(value, 4) for name, value in scores.items()},
        "notes": "25 epochs, Adam learning rate 0.001, 16/32 convolution channels. Compare the measured scores.",
    }))


if __name__ == "__main__":
    run_standalone()
