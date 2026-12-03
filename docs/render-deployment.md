# Deploy HyperFlow on Render

The repository includes a Render Blueprint at `render.yaml`. It defines a React static site and a FastAPI web service. The backend uses a persistent 1 GB disk for SQLite histories, so the Blueprint selects Render's paid Starter web-service plan. Review current prices in the Render dashboard before creating the services; deploying the Blueprint creates billable resources.

## Before deploying

The Render Blueprint enables a shared-password gate for HTTP APIs and WebSocket connections. Keep the password private and share it only with demo viewers. This is a lightweight classroom access gate, not individual user accounts or a high-security identity system. Never place provider keys in frontend settings or commit them to this repository.

Custom Python contract execution remains disabled by default. Do not set `HYPERFLOW_TRUST_LOCAL_CONTRACTS=1` on a public service: approved scripts run with the backend process's permissions and are not sandboxed.

## Blueprint setup

1. Push this configuration to the GitHub repository and create a new Blueprint in Render from that repository.
2. Review the two services, the 1 CPU/2 GB backend plan, and the persistent disk before confirming creation. The backend also installs the optional ML dependencies used by the model demos.
3. Set `HYPERFLOW_DEMO_PASSWORD` to a strong shared password in the backend service settings. Do not put it in `render.yaml` or Git.
4. When prompted, use the exact frontend origin (no trailing slash), such as `https://hyperflow-frontend.onrender.com`, for `HYPERFLOW_ALLOWED_ORIGINS`, `HYPERFLOW_WS_ALLOWED_ORIGINS`, and `HYPERFLOW_LIVE_COLLAB_ALLOWED_ORIGINS`. Replace it if Render assigns a different URL.
5. Add `OPENAI_API_KEY` and/or `ANTHROPIC_API_KEY` only in the backend service's Render Environment settings. Never put provider keys in frontend variables or Git.
6. Deploy the Blueprint. The frontend build receives the backend URL through `VITE_API_BASE_URL`. If changing that variable later, redeploy the frontend because Vite embeds it during the build.
7. Open the frontend URL, sign in with the shared password, then check backend health at `/` and verify AI, model runs, and collaboration with non-sensitive demo code/data.

## Operational notes

- The persistent disk retains SQLite history across backend restarts, but Render disks are attached to one service instance. Keep one backend instance; horizontal scaling needs shared database/storage and shared WebSocket coordination.
- The shared-password gate is in-memory and the Blueprint runs a single backend instance. Restarting the backend expires existing sign-in sessions.
- The frontend is a static site. Updating client code requires a new frontend build/deploy.
- The project uses optional ML extras in `backend/requirements-ml-extras.txt`; the Blueprint installs only `backend/requirements.txt`. Add heavy frameworks such as PyTorch only if the deployed service has enough memory and the demo requires them.
