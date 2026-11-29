"""A carefully trained PyTorch CNN on scikit-learn's small Digits dataset."""

import json

import numpy as np
import torch
from sklearn.datasets import load_digits
from sklearn.metrics import accuracy_score, f1_score, precision_score, recall_score
from sklearn.model_selection import train_test_split
from torch import nn
from torch.utils.data import DataLoader, TensorDataset


class CNNClassifier(nn.Module):
    def __init__(self):
        super().__init__()
        self.features = nn.Sequential(
            nn.Conv2d(1, 16, kernel_size=3, padding=1), nn.ReLU(), nn.MaxPool2d(2),
            nn.Conv2d(16, 32, kernel_size=3, padding=1), nn.ReLU(),
            nn.AdaptiveAvgPool2d((2, 2)),
        )
        self.output = nn.Linear(32 * 2 * 2, 10)

    def forward(self, images):
        return self.output(self.features(images).flatten(start_dim=1))


torch.manual_seed(42)
torch.set_num_threads(1)
digits = load_digits()
X = digits.images.astype(np.float32) / 16.0
y = digits.target.astype(np.int64)
X_train, X_test, y_train, y_test = train_test_split(
    X, y, test_size=0.25, stratify=y, random_state=42
)
train_data = TensorDataset(torch.from_numpy(X_train[:, None, :, :]), torch.from_numpy(y_train))
generator = torch.Generator().manual_seed(42)
train_loader = DataLoader(train_data, batch_size=64, shuffle=True, generator=generator)

model = CNNClassifier()
optimizer = torch.optim.Adam(model.parameters(), lr=0.001)
for _ in range(25):
    model.train()
    for images, labels in train_loader:
        optimizer.zero_grad()
        loss = nn.functional.cross_entropy(model(images), labels)
        loss.backward()
        optimizer.step()

model.eval()
with torch.inference_mode():
    y_pred = model(torch.from_numpy(X_test[:, None, :, :])).argmax(dim=1).numpy()

print(json.dumps({
    "tier": "perfect", "model": "CNNClassifier (PyTorch)", "dataset": "digits",
    "accuracy": round(float(accuracy_score(y_test, y_pred)), 4),
    "precision": round(float(precision_score(y_test, y_pred, average="weighted", zero_division=0)), 4),
    "recall": round(float(recall_score(y_test, y_pred, average="weighted", zero_division=0)), 4),
    "f1_score": round(float(f1_score(y_test, y_pred, average="weighted", zero_division=0)), 4),
    "notes": "25 epochs, Adam learning rate 0.001, 16/32 convolution channels. Tier name is not a score guarantee.",
}))
