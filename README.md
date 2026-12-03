# HyperFlow

HyperFlow is a prototype workspace for machine learning development. It combines a React and Chakra UI interface with a FastAPI backend for AI assistance, model experiments and tuning, benchmark tests, collaborative editing and debugging, and performance history.

## Contents

- [Features](#features)
- [Run locally](#run-locally)
- [Configure AI](#configure-ai)
- [Run checks](#run-checks)
- [VS Code extension](#vs-code-extension)
- [Deployment](#deployment)
- [Important limitations](#important-limitations)
- [Project map](#project-map)

## Features

- **AI assistant:** OpenAI or Anthropic suggestions, code completion, and error explanations; mock mode is available for setup.
- **Model experiments and tuning:** measured scikit-learn experiments, saved run history, LLM hyperparameter proposals, and adaptive search.
- **Model testing:** analyze supported Python model scripts, define metric thresholds, generate Jest checks, and save benchmark suites.
- **Collaborative workspace:** shared editor and rooms, presence, invite links, shared debugging issues, code snippets, and discussion.
- **Performance insights:** experiment scores, configuration comparisons, history, trends, and summaries of saved results.
- **Static analysis:** Ruff-backed Python checks and runtime issue capture.

The interface uses React, Chakra UI, TypeScript, and Vite. The backend uses Python, FastAPI, SQLite, and WebSockets. Model test suites use Jest as the test runner; the model code and metric calculations run in Python.

## Run locally

Use macOS, Python 3.11 or later, Node.js 22.12 or later, and npm. From the repository root:

```sh
python3 -m venv backend/.venv
backend/.venv/bin/python -m pip install -r backend/requirements.txt
backend/.venv/bin/python -m pip install -r backend/requirements-dev.txt
npm --prefix frontend ci
```

For the complete local LAN demo, run:

```sh
bash scripts/run-lan-demo.sh
```

The launcher starts the backend and frontend, selects available ports, and prints a Wi-Fi URL. Keep its terminal open while using the app. Devices must be on the same trusted network. Press **Ctrl+C** to stop both services. The script requires a detected macOS LAN interface and the local dependencies above.

For separate processes, start the backend from `backend/`:

```sh
cd backend
.venv/bin/python -m uvicorn app.main:app --reload --port 8001
```

Then in another terminal:

```sh
npm --prefix frontend run dev
```

Open the Vite URL shown in the terminal. The default frontend API target is `http://127.0.0.1:8001`; override it with `VITE_API_BASE_URL` in `frontend/.env.local` if needed. Provider keys belong only in the backend environment.

## Configure AI

Copy `backend/.env.example` to `backend/.env`. Set `AI_MODE=live` and add `OPENAI_API_KEY` or `ANTHROPIC_API_KEY` to use a live provider. Set `AI_MODE=mock` for clearly labeled mock responses. Restart FastAPI after changing environment values. Never commit `.env` files or put provider keys in frontend settings.

## Run checks

From the repository root:

```sh
PYTHONPATH=.:backend backend/.venv/bin/python -m pytest tests backend/app/testing -q
npm --prefix frontend test
```

The backend tests cover model, API, collaboration, and analysis paths. The frontend command runs the production TypeScript/Vite build, its Jest test, and browser-like UI/API contract checks. Model benchmark execution also requires Node.js and dependencies in `backend/app/testing`:

```sh
npm --prefix backend/app/testing ci
```

## VS Code extension

The local extension in [`vscode-extension/`](vscode-extension/README.md) launches this repository's existing local app inside a VS Code webview. It is a local development extension, currently macOS-only, and is not published to the Visual Studio Marketplace. Build its VSIX from the repository root with:

```sh
npm --prefix frontend ci
cd vscode-extension
npx @vscode/vsce package
```

Generated `.vsix` files are local build artifacts and are not tracked in Git.

## Deployment

[`render.yaml`](render.yaml) and [`docs/render-deployment.md`](docs/render-deployment.md) describe a Render deployment. Review service costs and configure secrets in Render before deploying. The public deployment setup keeps custom Python contract execution disabled by default.

## Important limitations

- This is a prototype, not a hosted IDE platform. The VS Code extension starts a local app; the LAN launcher is limited to a trusted local network.
- Custom model contracts execute with the backend user's permissions and are not sandboxed. Keep execution disabled for public deployments; only run code you trust locally.
- Hyperparameter suggestions are proposals. Results are meaningful only after an actual approved model run.
- Shared-password deployment access is intended for demos, not individual account security. SQLite and WebSocket state are configured for a single backend instance.
- PyTorch and XGBoost are optional dependencies. Install `backend/requirements-ml-extras.txt` only when the relevant model scripts need them.

## Project map

| Path | Purpose |
| --- | --- |
| `backend/app/ai/` | Provider-backed AI routes and suggestions |
| `backend/app/model/` | Model analysis and evaluation APIs |
| `backend/app/model_tuning/` | Experiments, tuning, and saved results |
| `backend/app/testing/` | Benchmark suite APIs and Jest runner |
| `backend/app/debugging/` | Static analysis and shared issues |
| `backend/app/live_collaboration/` | Realtime collaborative editing |
| `frontend/src/features/` | React application features |
| `demo_fixtures/` | Runnable examples and model contract template |
| `docs/` | API, collaboration, deployment, and workflow documentation |
| `scripts/run-lan-demo.sh` | Local macOS LAN demo launcher |
| `vscode-extension/` | Local VS Code extension source and instructions |
