# SGDClassifier demo fixtures

These four standalone scripts use scikit-learn's built-in Wine dataset. Each
prints one JSON object with `tier`, `model`, `dataset`, `accuracy`, `precision`,
`recall`, `f1_score`, and `notes`. The three precision/recall/F1 values use
weighted averaging for Wine's three classes.

From this directory, run one successful fixture with:

```sh
python 01_good_sgd.py
```

Run the intentionally limited setup with:

```sh
python 03_bad_sgd.py
```

Install scikit-learn in the active Python environment if it is not already
available:

```sh
python -m pip install scikit-learn
```

The tier names describe example configurations, not guaranteed score rankings.
SGD training can vary by scikit-learn version and random seed. Compare the JSON
metrics emitted by the scripts rather than assuming `perfect` will score 100%
or `bad` will always score lowest.
