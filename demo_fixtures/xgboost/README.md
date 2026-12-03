# XGBoost demo fixtures

Four `XGBClassifier` scripts use scikit-learn's Wine dataset and HyperFlow's
execution contract to report separate validation and holdout metrics. The
configurations cover different numbers of trees, tree depths, learning rates,
and regularization strengths.

On macOS, the demo launcher adds the OpenMP library bundled with PyTorch or
scikit-learn to the backend's library search path, so a separate Homebrew
`libomp` installation is not required for this project environment.

Install the dependencies if needed:

```sh
python -m pip install scikit-learn xgboost
```

Tier labels describe intended settings; they do not guarantee a particular
score ordering. Compare the measured results in HyperFlow. Contract execution
requires explicit local trust because it runs code with the backend user's
permissions.
