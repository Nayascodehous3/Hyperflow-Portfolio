# Backend

The FastAPI service implements AI assistance, model analysis and evaluation, experiment history and tuning, benchmark suites, static analysis, collaborative debugging, and live collaboration.

## Local setup

Install development dependencies, then run from the repository root:

```sh
python3 -m venv backend/.venv
backend/.venv/bin/python -m pip install -r backend/requirements.txt
```

Copy `.env.example` to `.env` to configure local AI providers. Run the service from this directory:

```sh
cd backend
.venv/bin/python -m uvicorn app.main:app --reload --port 8001
```

The frontend uses port 8001 by default. Keep provider credentials in the backend environment only.

## AI providers

`AI_MODE=mock` returns clearly labeled setup responses without calling a provider. For live AI, set `AI_MODE=live` with `OPENAI_API_KEY` or `ANTHROPIC_API_KEY`, then restart FastAPI. The backend selects the configured provider and keeps keys out of browser code. OpenAI requests use a bounded timeout; provider calls do not retry automatically.

The performance insight summary sends the selected saved run's model name, dataset label, split, and measured scores to the configured provider. It does not send source code.

## Optional model libraries and execution

The base requirements include scikit-learn model workflows. PyTorch and XGBoost are optional; install `requirements-ml-extras.txt` only when a selected model needs them.

Custom Python model contracts are disabled by default. To enable trusted local contracts for a local demo, set `HYPERFLOW_TRUST_LOCAL_CONTRACTS=1` in the backend environment and restart the server. Approved scripts run with the backend user's permissions; the worker timeout is not a security sandbox. Never enable this option for untrusted scripts or a public service.

## Automated benchmark runner

The model-testing feature invokes Jest from `app/testing/`. Install its pinned dependencies with:

```sh
npm --prefix backend/app/testing ci
```

The API reports a clear runner-unavailable error if Node.js or those dependencies are missing. Jest executes generated checks against measured Python results; it does not train models itself.

## Tests

From the repository root:

```sh
backend/.venv/bin/python -m pip install -r backend/requirements-dev.txt
PYTHONPATH=.:backend backend/.venv/bin/python -m pytest tests backend/app/testing
```

The repository's `tests/` directory covers API, model, issue, runtime, static analysis, and collaboration behavior.
