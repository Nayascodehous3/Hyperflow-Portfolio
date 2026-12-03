"""Well trained XGBoost model, executable through HyperFlow's contract."""

from sklearn.datasets import load_wine
from sklearn.metrics import accuracy_score, f1_score, precision_score, recall_score
from sklearn.model_selection import train_test_split
from xgboost import XGBClassifier


HYPERFLOW = {
    "model_name": "XGBoostClassifier (well-trained)",
    "dataset_name": "Wine",
    "dataset_source": "sklearn",
    "params": {
        "n_estimators": 250,
        "learning_rate": 0.03,
        "max_depth": 3,
        "subsample": 0.9,
        "colsample_bytree": 0.9,
        "reg_lambda": 1.0,
        "random_state": 42,
    },
    "metrics": {"accuracy": "max", "precision": "max", "recall": "max", "f1_score": "max"},
}


def prepare_data(dataset_path=None):
    if dataset_path:
        raise ValueError("This example uses sklearn Wine and does not accept an uploaded CSV.")
    features, labels = load_wine(return_X_y=True)
    trainval_x, test_x, trainval_y, test_y = train_test_split(
        features, labels, test_size=0.25, stratify=labels, random_state=42
    )
    train_x, validation_x, train_y, validation_y = train_test_split(
        trainval_x, trainval_y, test_size=0.2, stratify=trainval_y, random_state=42
    )
    from joblib import hash as data_hash
    return {
        "content_id": data_hash((features, labels), hash_name="sha1"),
        "train": (train_x, train_y),
        "validation": (validation_x, validation_y),
        "refit": (trainval_x, trainval_y),
        "test": (test_x, test_y),
    }


def create_model(params):
    return XGBClassifier(
        objective="multi:softprob",
        num_class=3,
        eval_metric="mlogloss",
        n_jobs=1,
        verbosity=0,
        **params,
    )


def train(model, data, params):
    model.fit(*data)
    return model


def evaluate(model, data):
    features, labels = data
    predictions = model.predict(features)
    return {
        "accuracy": float(accuracy_score(labels, predictions)),
        "precision": float(precision_score(labels, predictions, average="weighted", zero_division=0)),
        "recall": float(recall_score(labels, predictions, average="weighted", zero_division=0)),
        "f1_score": float(f1_score(labels, predictions, average="weighted", zero_division=0)),
    }
