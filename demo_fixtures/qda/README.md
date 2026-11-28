# QDA demo fixtures

These seven standalone scripts use scikit-learn's built-in Wine dataset. The
first six print one JSON object with `tier`, `model`, `dataset`, `accuracy`,
`precision`, `recall`, `f1_score`, and `notes`. Weighted averages are used for
precision, recall, and F1 because Wine has three classes.

Install the Python packages in your active environment if needed:

```sh
python -m pip install scikit-learn ruff
```

Run a successful case with:

```sh
python 01_perfect_qda.py
```

Run the bad-but-successful case with Ruff and then execute it:

```sh
ruff check 06_bad_qda.py
python 06_bad_qda.py
```

The intentionally crashing fixture has three separate modes. Run just one at a
time so the first invalid condition does not hide the others:

```sh
python 07_horrible_qda.py --failure priors
python 07_horrible_qda.py --failure reg-param
python 07_horrible_qda.py --failure shape
```

These tier names are labels for example configurations, not promises that
accuracy will fall in a particular order. Scores can vary by dependency version
and data split. Compare the JSON results that actually run. In recent
scikit-learn versions, QDA's `reg_param` is validated to the range 0–1, but
rank-deficiency warnings may appear as `LinAlgWarning` rather than `UserWarning`.
