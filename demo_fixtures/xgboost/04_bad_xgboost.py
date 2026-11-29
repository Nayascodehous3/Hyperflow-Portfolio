"""An intentionally under-trained XGBoost setup for troubleshooting demos."""

import json

from sklearn.datasets import load_wine
from sklearn.metrics import accuracy_score, f1_score, precision_score, recall_score
from sklearn.model_selection import train_test_split
from xgboost import XGBClassifier

X, y = load_wine(return_X_y=True)
X_train, X_test, y_train, y_test = train_test_split(
    X, y, test_size=0.25, stratify=y, random_state=42
)
# Too few shallow trees and an unusually small learning rate are intentional.
model = XGBClassifier(
    objective="multi:softprob", num_class=3, eval_metric="mlogloss",
    n_estimators=2, learning_rate=0.01, max_depth=1,
    n_jobs=1, random_state=42, verbosity=0,
)
model.fit(X_train, y_train)
y_pred = model.predict(X_test)

print(json.dumps({
    "tier": "bad", "model": "XGBClassifier", "dataset": "wine",
    "accuracy": round(float(accuracy_score(y_test, y_pred)), 4),
    "precision": round(float(precision_score(y_test, y_pred, average="weighted", zero_division=0)), 4),
    "recall": round(float(recall_score(y_test, y_pred, average="weighted", zero_division=0)), 4),
    "f1_score": round(float(f1_score(y_test, y_pred, average="weighted", zero_division=0)), 4),
    "notes": "Intentionally under-trained: 2 estimators, depth 1, learning_rate=0.01. It should complete and report real metrics; the score is not guaranteed to be lowest.",
}))
