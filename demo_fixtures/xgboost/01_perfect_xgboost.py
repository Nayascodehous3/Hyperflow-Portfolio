"""A carefully tuned XGBoost classifier baseline on the Wine dataset."""

import json

from sklearn.datasets import load_wine
from sklearn.metrics import accuracy_score, f1_score, precision_score, recall_score
from sklearn.model_selection import train_test_split
from xgboost import XGBClassifier

X, y = load_wine(return_X_y=True)
X_train, X_test, y_train, y_test = train_test_split(
    X, y, test_size=0.25, stratify=y, random_state=42
)
model = XGBClassifier(
    objective="multi:softprob", num_class=3, eval_metric="mlogloss",
    n_estimators=250, learning_rate=0.03, max_depth=3,
    subsample=0.9, colsample_bytree=0.9, n_jobs=1, random_state=42,
    verbosity=0,
)
model.fit(X_train, y_train)
y_pred = model.predict(X_test)

print(json.dumps({
    "tier": "perfect", "model": "XGBClassifier", "dataset": "wine",
    "accuracy": round(float(accuracy_score(y_test, y_pred)), 4),
    "precision": round(float(precision_score(y_test, y_pred, average="weighted", zero_division=0)), 4),
    "recall": round(float(recall_score(y_test, y_pred, average="weighted", zero_division=0)), 4),
    "f1_score": round(float(f1_score(y_test, y_pred, average="weighted", zero_division=0)), 4),
    "notes": "Multi-class soft probabilities; 250 estimators, learning_rate=0.03, max_depth=3. Tier name is not a score guarantee.",
}))
