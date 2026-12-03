# Frontend

React, TypeScript, Chakra UI, and Vite provide the HyperFlow workspace interface.

## Local development

From the repository root:

```sh
npm --prefix frontend ci
npm --prefix frontend run dev
```

Vite proxies API and WebSocket requests to `http://127.0.0.1:8001` by default. Set `VITE_API_BASE_URL` in `frontend/.env.local` only when the backend uses another address. Never put AI provider keys in frontend environment files.

## Feature areas

- `src/features/ai-assistant/` provides the AI conversation interface.
- `src/features/editor/` contains the code workspace, suggestions, analysis, evaluation, and shared room entry points.
- `src/features/hyperparameter-tuning/` and `src/features/experiments/` provide experiment runs, tuning proposals, and history views.
- `src/features/automated-testing/` analyzes supported scripts, defines metric thresholds, and creates saved Jest benchmark suites.
- `src/features/metrics/` displays saved scores, history, comparisons, and trends.
- `src/features/debugging/` and `src/features/collaborative-debugging/` present shared issues and discussion.
- `src/features/live-collaboration/` implements the collaborative editor and room flows.
- `src/features/dashboard/` and `src/features/overview/` summarize workspace activity.

Model testing requires Python model support on the backend and Node/Jest dependencies under `backend/app/testing`. Its results are generated from model metrics; the browser does not execute Python code.

## Build and checks

```sh
npm --prefix frontend run build
npm --prefix frontend test
```

`npm test` builds the TypeScript/Vite application, runs Jest, and checks the AI assistant API contract.
