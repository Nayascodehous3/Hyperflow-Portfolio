"""Run one intentional QDA failure at a time to exercise traceback capture.

Examples:
    python 07_horrible_qda.py --failure priors
    python 07_horrible_qda.py --failure reg-param
    python 07_horrible_qda.py --failure shape

The default is `shape`. Each mode is allowed to fail with a traceback on purpose.
"""

import argparse
import sys  # Intentionally unused: Ruff should report F401 for this demo.

from sklearn.datasets import load_wine
from sklearn.discriminant_analysis import QuadraticDiscriminantAnalysis
from sklearn.model_selection import train_test_split

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument(
    "--failure",
    choices=("priors", "reg-param", "shape"),
    default="shape",
    help="Choose which invalid condition should raise the traceback.",
)
failure = parser.parse_args().failure

X, y = load_wine(return_X_y=True)
X_train, X_test, y_train, _ = train_test_split(
    X, y, test_size=0.25, stratify=y, random_state=42
)

if failure == "priors":
    # Invalid: these priors do not sum to one.
    model = QuadraticDiscriminantAnalysis(priors=[0.6, 0.6, 0.6], reg_param=0.05)
elif failure == "reg-param":
    # Invalid: current scikit-learn validates reg_param as a value from 0 to 1.
    model = QuadraticDiscriminantAnalysis(reg_param=2.5)
else:
    model = QuadraticDiscriminantAnalysis(reg_param=0.05)

model.fit(X_train, y_train)

if failure == "shape":
    # Intentional mismatch: the fitted model expects all 13 wine features.
    model.predict(X_test[:, :-2])
