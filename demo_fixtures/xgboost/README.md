# XGBoost demo fixtures

Four standalone `XGBClassifier` scripts use scikit-learn's Wine dataset. They
print JSON with accuracy, weighted precision, weighted recall, and weighted F1.
The configurations cover different numbers of trees, tree depths, learning
rates, and regularization strengths.

Install the dependencies if needed:

```sh
python -m pip install scikit-learn xgboost
```

Run any fixture from this folder, for example `python 01_perfect_xgboost.py`.
The tier labels describe intended settings; they do not guarantee a particular
score ordering. Compare the actual JSON results.
