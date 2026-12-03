"""An intentionally weak SGDClassifier setup for troubleshooting demos."""

HYPERFLOW_DISPLAY_NAME = 'SGDClassifier · Bad tier'

import json

from sklearn.datasets import load_wine
from sklearn.linear_model import SGDClassifier
from sklearn.metrics import accuracy_score, f1_score, precision_score, recall_score
from sklearn.model_selection import train_test_split

X, y = load_wine(return_X_y=True)
X_train, X_test, y_train, y_test = train_test_split(
    X, y, test_size=0.25, stratify=y, random_state=42
)

# Deliberately omit scaling and stop after one pass to demonstrate a weak setup.
model = SGDClassifier(
    loss="hinge",
    penalty="l2",
    alpha=0.0001,
    max_iter=1,
    tol=None,
    random_state=42,
)
model.fit(X_train, y_train)
y_pred = model.predict(X_test)

print(json.dumps({
    "tier": "bad",
    "model": "SGDClassifier",
    "dataset": "wine",
    "accuracy": round(float(accuracy_score(y_test, y_pred)), 4),
    "precision": round(float(precision_score(y_test, y_pred, average="weighted", zero_division=0)), 4),
    "recall": round(float(recall_score(y_test, y_pred, average="weighted", zero_division=0)), 4),
    "f1_score": round(float(f1_score(y_test, y_pred, average="weighted", zero_division=0)), 4),
    "notes": "Intentional issues: unscaled features and only one training iteration. The estimator may emit a ConvergenceWarning; its measured score is not guaranteed to be the lowest.",
}))
