"""QDA fixture for Ruff findings and rank-deficient covariance warnings."""

import json
import os  # Intentionally unused: Ruff should report F401 for this demo.

import numpy as np
from sklearn.datasets import load_wine
from sklearn.discriminant_analysis import QuadraticDiscriminantAnalysis
from sklearn.metrics import accuracy_score, f1_score, precision_score, recall_score
from sklearn.model_selection import train_test_split

X, y = load_wine(return_X_y=True)
# Repeated columns make each class covariance rank deficient / collinear.
X_collinear = np.hstack([X, X[:, :5], X[:, :5]])
X_train, X_test, y_train, y_test = train_test_split(
    X_collinear, y, test_size=0.75, stratify=y, random_state=42
)

model = QuadraticDiscriminantAnalysis(reg_param=0.0)
model.fit(X_train, y_train)
y_pred = model.predict(X_test)

print(json.dumps({
    "tier": "bad",
    "model": "QuadraticDiscriminantAnalysis",
    "dataset": "wine",
    "accuracy": round(float(accuracy_score(y_test, y_pred)), 4),
    "precision": round(float(precision_score(y_test, y_pred, average="weighted", zero_division=0)), 4),
    "recall": round(float(recall_score(y_test, y_pred, average="weighted", zero_division=0)), 4),
    "f1_score": round(float(f1_score(y_test, y_pred, average="weighted", zero_division=0)), 4),
    "notes": "Intentional unused import, duplicated collinear features, 25% training split, and reg_param=0.0. QDA/scientific-library versions can report rank deficiency with different warning classes.",
}))
