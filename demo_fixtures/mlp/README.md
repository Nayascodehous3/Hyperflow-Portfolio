# MLPClassifier demo fixtures

Four standalone scikit-learn `MLPClassifier` scripts use the built-in Wine
dataset and emit JSON metrics (accuracy, weighted precision, weighted recall,
and weighted F1). The good and perfect examples scale numeric features; the
okay and bad examples limit training to demonstrate configuration differences.

Run a fixture from this folder, for example:

```sh
python 01_perfect_mlp.py
python 04_bad_mlp.py
```

Install dependencies if needed with `python -m pip install scikit-learn`.
Tier names are descriptive labels, not guaranteed score rankings. MLP training
may emit `ConvergenceWarning` when it reaches its iteration limit.
