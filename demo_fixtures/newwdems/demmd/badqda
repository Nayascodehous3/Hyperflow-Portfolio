"""A weak but executable QDA baseline for HyperFlow comparisons."""

HYPERFLOW_DISPLAY_NAME = 'QDA · Bad tier'

import json

from sklearn.datasets import load_wine
from sklearn.discriminant_analysis import QuadraticDiscriminantAnalysis
from sklearn.metrics import accuracy_score, f1_score, precision_score, recall_score
from sklearn.model_selection import train_test_split

X, y = load_wine(return_X_y=True)
# The small training partition and absent covariance regularization are
# intentional. The split remains stratified and reproducible.
X_train, X_test, y_train, y_test = train_test_split(
    X, y, test_size=0.25, stratify=y, random_state=42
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
    "notes": "Intentionally small training split and no covariance regularization. This is a real weak baseline, not a guaranteed score tier.",
}))
