# Member 3: automated testing and hyperparameter optimization

**Owner:** Kaitlyn Pearson

Analyze supported Python machine-learning scripts, run user-approved model experiments in a bounded worker process, save measured metrics, compare runs, and let users review and approve AI-proposed parameter changes.

## Scope

- `POST /model/analyze` inspects a Python script and detects supported estimators, datasets, metrics, and tunable parameters.
- `POST /model/runs` evaluates an approved baseline; `POST /model/runs/{run_id}/rerun` evaluates a user-approved parameter proposal.
- `POST /model/runs/{run_id}/recommend` requests an untested AI proposal for user review.
- `GET /model/runs` and `GET /model/runs/{run_id}` return saved history and detailed measured results; `GET /model/runs/{run_id}/compare` compares runs.
- Runs include validation and holdout test metrics, saved parameters, and optional threshold checks.
- Model source is executed in a separate worker with a five-minute time limit. Custom models must provide the `HYPERFLOW` metadata and `prepare_data`, `create_model`, `train`, and `evaluate` functions, as shown in `demo_fixtures/model_contract_template.py` and `demo_fixtures/cnn/02_good_cnn.py`.
- Contract execution is disabled by default. To enable trusted local contract runs, start the backend from `backend/` with `HYPERFLOW_TRUST_LOCAL_CONTRACTS=1 python3 -m uvicorn app.main:app --reload --port 8001`. The user must still approve execution in the UI. Contract code runs with the backend user's permissions; the worker timeout is not a security sandbox.
- The base backend requirements include scikit-learn. Install optional model framework libraries (for example `python3 -m pip install -r requirements-ml-extras.txt` for PyTorch and XGBoost) in the backend virtual environment used by Uvicorn. TensorFlow must be installed separately for the target platform.
- The contract must return `train`, `validation`, `refit`, and `test` pairs from `prepare_data`; `evaluate` must return each metric declared in `HYPERFLOW["metrics"]`. Hyperparameters declared in `HYPERFLOW["params"]` are available to the tuning and recommendation flow. Set `model_name`, `dataset_name`, and optionally `dataset_source` in `HYPERFLOW` so saved runs are labeled clearly; otherwise HyperFlow infers common model and scikit-learn dataset names when possible.
- AI recommendations use Claude when `ANTHROPIC_API_KEY` is set, otherwise OpenAI when `OPENAI_API_KEY` is set. Recommendations are untested proposals; users approve any subsequent run.
- SQLite history defaults beneath the backend package. `HYPERFLOW_TUNING_DB` selects a custom database path.

The older `/api/experiments` demo in `app.model` remains mounted separately. This package is exposed at `/model` so existing local work is preserved while the teammate workflow is integrated.
