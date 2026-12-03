"""An intentionally under-trained MLPClassifier without feature scaling."""

HYPERFLOW_DISPLAY_NAME = 'MLPClassifier · Bad tier'

import json

from sklearn.datasets import load_wine
from sklearn.metrics import accuracy_score, f1_score, precision_score, recall_score
from sklearn.model_selection import train_test_split
from sklearn.neural_network import MLPClassifier

X, y = load_wine(return_X_y=True)
X_train, X_test, y_train, y_test = train_test_split(
    X, y, test_size=0.25, stratify=y, random_state=42
)
# Intentionally omit StandardScaler and allow only a few training iterations.
model = MLPClassifier(
    hidden_layer_sizes=(8,), alpha=0.1, learning_rate_init=0.01,
    max_iter=5, tol=0.0001, random_state=42,
)
model.fit(X_train, y_train)
y_pred = model.predict(X_test)

print(json.dumps({
    "tier": "bad", "model": "MLPClassifier", "dataset": "wine",
    "accuracy": round(float(accuracy_score(y_test, y_pred)), 4),
    "precision": round(float(precision_score(y_test, y_pred, average="weighted", zero_division=0)), 4),
    "recall": round(float(recall_score(y_test, y_pred, average="weighted", zero_division=0)), 4),
    "f1_score": round(float(f1_score(y_test, y_pred, average="weighted", zero_division=0)), 4),
    "notes": "Intentional issues: no feature scaling and only 5 training iterations. The estimator may warn about convergence; the score is not guaranteed to be lowest.",
}))
