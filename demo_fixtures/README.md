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
| `xgboost/` | XGBoost: well-trained, good, modest, and underfit settings | Wine | scikit-learn, xgboost |
| `cnn/` | PyTorch CNN: well-trained, good, short-training, and underfit settings | Digits | scikit-learn, torch |

Standalone fixture scripts print JSON with `tier`, `model`, `dataset`,
`accuracy`, `precision`, `recall`, `f1_score`, and `notes`. HyperFlow runs
measure validation and holdout scores directly. Precision, recall, and F1 use
weighted averaging for multi-class results. Tier names describe example
configurations; they do not promise a specific score or score ordering.

The overview's Model demo library lists every Python model fixture and lets
you filter by family or search by tier. Open a script, review the detected
model, analyze it, and approve a measured evaluation. Custom execution
contracts run with the backend user's permissions; only enable contract
execution when you trust the selected code. Each family README lists its
optional package requirements.
