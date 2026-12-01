# HyperFlow frontend

The frontend is a React and Chakra UI workspace for the HyperFlow VS Code
project. It includes an overview dashboard, a Python code and AI-assistance
layout with solo and real-time collaborative editing, experiment
submission/history, model metrics and configuration comparison, shared
debugging, and a test-results screen.

## Start the UI

From this directory, install dependencies and start Vite:

```sh
npm install
npm run dev
```

The development server proxies `/api`, `/ai`, and `/ws` to
`http://127.0.0.1:8001` by default. If the backend runs elsewhere, copy
`.env.example` to `.env` and set
`VITE_API_BASE_URL`. The live debugging socket defaults to `/ws/debug` on that
API host; set `VITE_DEBUG_WEBSOCKET_URL` only to override it. Do not put provider
keys in frontend env files.

## Frontend areas

- `src/components/` contains the app shell, shared panels, metric cards, empty
  states, experiment table, and trend chart.
- `src/features/dashboard/` displays saved experiment and issue summaries.
- `src/features/editor/` is the unified Code workspace. It checks Python syntax locally as you type and calls the
  `/api/debug/analyze` Ruff endpoint as you type, and calls `/ai/suggest-code`
  and `/ai/explain-error` using the backend's request and response fields. Live
  Ruff findings include rule codes and line locations and can be shared to the
  debugging room with the current code snippet; code is analyzed, not executed.
  Start a shared room or join by invite link to edit collaboratively in that
  same workspace; the same Ruff analysis and assistant actions remain available.
- `src/features/experiments/` runs measured Gradient Boosting experiments,
  asks the configured LLM for hyperparameter proposals from experiment history,
  and starts adaptive epsilon-greedy bandit searches.
- `src/features/metrics/` displays measured metrics, history, trends, and selected
  configuration comparisons.
- `src/features/live-collaboration/` contains the Yjs and WebSocket shared editor
  used by the unified workspace. Room links open directly into the Code workspace.
- `src/features/debugging/` uses `/api/issues`, snippet, and discussion endpoints to
  share issues and code, update status, and request AI explanations. It refreshes
  on WebSocket changes, shows connected teammate presence, and reconnects when
  the socket drops.
- `src/features/testing/` is ready for the test-results API contract. That
  endpoint is not in the current project outline, so the page does not show
  fabricated test outcomes.

## Current API integration

AI and collaborative debugging paths and payloads match the current backend
schemas. Live Ruff analysis is available through `/api/debug/analyze`; install
Ruff in the backend's Python environment. Experiment routes provide actual
Gradient Boosting results on the scikit-learn Wine dataset and persist the
history in SQLite. Hyperparameter recommendations are untested until run. The
automated tuner records measured rewards and uses an epsilon-greedy feedback
policy across sessions. Install model dependencies with
`pip install -r backend/requirements.txt`. Metric values are formatted as
percentages when provided as fractions from 0 to 1.

## Build

```sh
npm run build
```

## Shared UI shell

# Frontend

**Owner:** Leah Brown (shared UI shell and navigation)

Build the React and Chakra UI interface here. Keep feature screens and components under `src/features/` and reusable layout components under `src/components/`.

## Work areas

- Dashboard, navigation, and code editor layout
- Shared design components and frontend-to-backend integration
- Model metrics and experiment charts: `src/features/metrics/` (Mikayla Brown)

## Run the frontend locally

Use Node.js 22.12 or later in the 22.x line. If you use NVM, select your installed
Node 22 version before running npm. From the repository root, run:

```sh
nvm use 22
cd frontend
npm ci
npm run dev
```

Run the commands in order. `npm ci` installs the versions in `package-lock.json`.
Open [http://localhost:5173](http://localhost:5173) in your browser, or use the
address Vite prints if it picks a different port. Keep the terminal open while
you work. Press **Ctrl+C** in that terminal to stop the server.

To check TypeScript and create a production build, run `npm run build` from
`frontend/`. Vite writes the built files to `dist/`.
