"""QDA with intentionally skewed class priors and an unstratified split."""

HYPERFLOW_DISPLAY_NAME = 'QDA · Okay tier'

import json

from sklearn.datasets import load_wine
from sklearn.discriminant_analysis import QuadraticDiscriminantAnalysis
from sklearn.metrics import accuracy_score, f1_score, precision_score, recall_score
from sklearn.model_selection import train_test_split

X, y = load_wine(return_X_y=True)
X_train, X_test, y_train, y_test = train_test_split(
    X, y, test_size=0.40, random_state=12
)

model = QuadraticDiscriminantAnalysis(
    priors=[0.70, 0.20, 0.10], reg_param=0.98
)
model.fit(X_train, y_train)
y_pred = model.predict(X_test)

print(json.dumps({
    "tier": "okay",
    "model": "QuadraticDiscriminantAnalysis",
    "dataset": "wine",
    "accuracy": round(float(accuracy_score(y_test, y_pred)), 4),
    "precision": round(float(precision_score(y_test, y_pred, average="weighted", zero_division=0)), 4),
    "recall": round(float(recall_score(y_test, y_pred, average="weighted", zero_division=0)), 4),
    "f1_score": round(float(f1_score(y_test, y_pred, average="weighted", zero_division=0)), 4),
    "notes": "Unstratified 60/40 split, priors=[0.70, 0.20, 0.10], reg_param=0.98. The deliberately skewed setup is for comparison, not a guaranteed score tier.",
}))
