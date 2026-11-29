# HyperFlow demo fixtures

These scripts are small, repeatable examples for checking model execution,
metric capture, and experiment comparison. They use built-in datasets; no
external dataset download is needed.

| Folder | Model examples | Dataset | Additional dependency |
| --- | --- | --- | --- |
| `qda/` | QDA: clean, varied, warning, and error cases | Wine | scikit-learn |
| `sgd/` | SGDClassifier: perfect, good, okay, and bad settings | Wine | scikit-learn |
| `gradient_boosting/` | Strong and under-trained gradient boosting | Wine | scikit-learn |
| `mlp/` | MLPClassifier: perfect, good, okay, and bad settings | Wine | scikit-learn |
| `xgboost/` | XGBoost: perfect, good, okay, and bad settings | Wine | scikit-learn, xgboost |
| `cnn/` | PyTorch CNN: perfect, good, okay, and bad settings | Digits | scikit-learn, torch |

The successful fixtures print JSON with `tier`, `model`, `dataset`, `accuracy`,
`precision`, `recall`, `f1_score`, and `notes`. Precision, recall, and F1 use
weighted averaging for multi-class results. The tier names describe example
configurations; they do not promise a specific score or score ordering.

Each model folder has its own README with run instructions and any package
requirements. Install optional libraries only for the fixture families you
plan to run.
