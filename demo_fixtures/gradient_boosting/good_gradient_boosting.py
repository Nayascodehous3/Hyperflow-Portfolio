"""A well-tuned GradientBoostingClassifier baseline for the Wine dataset."""

HYPERFLOW_DISPLAY_NAME = 'Gradient Boosting · Good tier'

import json

from sklearn.datasets import load_wine
from sklearn.ensemble import GradientBoostingClassifier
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
    GradientBoostingClassifier(
        n_estimators=150,
        learning_rate=0.05,
        max_depth=2,
        subsample=0.9,
        random_state=42,
    ),
)
model.fit(X_train, y_train)
y_pred = model.predict(X_test)

print(json.dumps({
    "tier": "good",
    "model": "GradientBoostingClassifier",
    "dataset": "wine",
    "accuracy": round(float(accuracy_score(y_test, y_pred)), 4),
    "precision": round(float(precision_score(y_test, y_pred, average="weighted", zero_division=0)), 4),
    "recall": round(float(recall_score(y_test, y_pred, average="weighted", zero_division=0)), 4),
    "f1_score": round(float(f1_score(y_test, y_pred, average="weighted", zero_division=0)), 4),
    "notes": "Stratified 75/25 split; StandardScaler; n_estimators=150, learning_rate=0.05, max_depth=2, subsample=0.9. The tier is descriptive; use the measured scores.",
}))
