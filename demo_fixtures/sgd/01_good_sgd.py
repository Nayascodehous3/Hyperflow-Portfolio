"""A scaled SGDClassifier setup with a different loss and regularization."""

HYPERFLOW_DISPLAY_NAME = 'SGDClassifier · Good tier'

import json

from sklearn.datasets import load_wine
from sklearn.linear_model import SGDClassifier
from sklearn.metrics import accuracy_score, f1_score, precision_score, recall_score
from sklearn.model_selection import train_test_split
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

X, y = load_wine(return_X_y=True)
X_train, X_test, y_train, y_test = train_test_split(
    X, y, test_size=0.25, stratify=y, random_state=42
)

model = make_pipeline(
    StandardScaler(),
    SGDClassifier(
        loss="hinge",
        penalty="l2",
        alpha=0.001,
        max_iter=2000,
        tol=1e-4,
        random_state=42,
    ),
)
model.fit(X_train, y_train)
y_pred = model.predict(X_test)

print(json.dumps({
    "tier": "good",
    "model": "SGDClassifier",
    "dataset": "wine",
    "accuracy": round(float(accuracy_score(y_test, y_pred)), 4),
    "precision": round(float(precision_score(y_test, y_pred, average="weighted", zero_division=0)), 4),
    "recall": round(float(recall_score(y_test, y_pred, average="weighted", zero_division=0)), 4),
    "f1_score": round(float(f1_score(y_test, y_pred, average="weighted", zero_division=0)), 4),
    "notes": "Scaled features; hinge loss, L2 penalty, alpha=0.001, max_iter=2000. Compare actual metrics with the other configurations.",
}))
