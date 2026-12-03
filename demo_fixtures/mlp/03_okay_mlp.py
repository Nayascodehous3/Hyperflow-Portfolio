"""A limited-training MLPClassifier setup for comparison."""

HYPERFLOW_DISPLAY_NAME = 'MLPClassifier · Okay tier'

import json

from sklearn.datasets import load_wine
from sklearn.metrics import accuracy_score, f1_score, precision_score, recall_score
from sklearn.model_selection import train_test_split
from sklearn.neural_network import MLPClassifier
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

X, y = load_wine(return_X_y=True)
X_train, X_test, y_train, y_test = train_test_split(
    X, y, test_size=0.25, stratify=y, random_state=42
)
model = make_pipeline(
    StandardScaler(),
    MLPClassifier(hidden_layer_sizes=(16,), alpha=0.01, max_iter=40,
                  tol=1e-3, random_state=42),
)
model.fit(X_train, y_train)
y_pred = model.predict(X_test)

print(json.dumps({
    "tier": "okay", "model": "MLPClassifier", "dataset": "wine",
    "accuracy": round(float(accuracy_score(y_test, y_pred)), 4),
    "precision": round(float(precision_score(y_test, y_pred, average="weighted", zero_division=0)), 4),
    "recall": round(float(recall_score(y_test, y_pred, average="weighted", zero_division=0)), 4),
    "f1_score": round(float(f1_score(y_test, y_pred, average="weighted", zero_division=0)), 4),
    "notes": "Scaled features but a short training budget (max_iter=40) and stronger regularization (alpha=0.01). Scores are measured, not predetermined.",
}))
