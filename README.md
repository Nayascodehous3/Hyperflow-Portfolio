# Project Title: HyperFlow — AI-Assisted ML Workflow Optimizer

HyperFlow is a machine-learning development workspace that brings model analysis, experiment runs, hyperparameter tuning, benchmark checks, AI assistance, collaborative debugging, and performance history into one application. It helps ML teams inspect model code, run supported experiments, compare measured results, and collaborate on issues. The application is a workflow tool; it does not have one fixed project model or a single project-wide score.


## Project Vision & Leadership

HyperFlow was originally conceptualized by Anaya Efferson as an AI-assisted machine learning development workspace designed to simplify model optimization, debugging, testing, and collaboration.

The project was developed collaboratively by a five-member software engineering team.

## My Technical Contributions

**Anaya Efferson | Project Concept Creator & Collaborative Debugging Developer**

- Collaborative debugging workspace development
- Static and runtime code analysis integration
- Real-time collaboration using WebSockets
- Issue tracking and management
- Debugging dashboard API development
- Frontend and backend debugging integration
- Automated testing and technical documentation


## 👥 Team Members & Contributions

The roles below follow the project team plan. Confirm each GitHub username and contribution with the member before final submission.

- **Leah Brown ** — Frontend and user interface integration.
- **Taniyah Payton ** — AI suggestions and provider integration.
- **Kaitlyn Pearson (GitHub username: `kapea8`)** — Model execution, hyperparameter tuning, and evaluation.
- **Mikayla Brown** — Performance monitoring and dashboard integration.
- **Anaya Efferson (GitHub username: `Nayascodehous3`)** — Collaborative debugging, issue tracking, and real-time collaboration.

---

## 🚀 Live Demo

- **Application URL:** Not deployed yet. Add the public deployment URL here after deployment and verify that it is accessible during the presentation.
- The repository includes a Render deployment configuration in [`render.yaml`](render.yaml); this configuration alone does not mean a live service has been deployed.

### 🎥 Project Walkthrough

![HyperFlow demo walkthrough](assets/demo.gif)

This animated walkthrough shows the HyperFlow interface and its live project dashboard.

---

## 🛠️ Installation & Setup

### Prerequisites

- Python 3.11 or later
- Node.js 22.12 or later and npm
- Git

### Local Installation

```bash
# Clone the repository
git clone https://github.com/KaylaBro0/hyperflow.git
cd hyperflow

# Create and install the Python environment
python3 -m venv backend/.venv
backend/.venv/bin/python -m pip install -r backend/requirements.txt
backend/.venv/bin/python -m pip install -r backend/requirements-dev.txt

# Install the frontend dependencies
npm --prefix frontend ci
```

To start the full local demo on macOS:

```bash
bash scripts/run-lan-demo.sh
```

The launcher starts the backend and frontend and prints a local network URL. Keep its terminal open while using HyperFlow. Devices must be on the same trusted network. Press **Ctrl+C** to stop the services.

To start the services separately, run the backend from one terminal:

```bash
cd backend
.venv/bin/python -m uvicorn app.main:app --reload --port 8001
```

Then run the frontend from another terminal:

```bash
npm --prefix frontend run dev
```

Open the Vite URL printed by the frontend. The default API address is `http://127.0.0.1:8001`. Provider keys belong in the backend environment only; see [`backend/.env.example`](backend/.env.example). Never commit `.env` files or expose provider keys in frontend configuration.

For real OpenAI suggestions, set `AI_MODE=live` and `OPENAI_API_KEY` in the backend environment, then restart FastAPI. `AI_MODE=mock` returns clearly labeled sample responses.

### Run checks

From the repository root:

```bash
PYTHONPATH=.:backend backend/.venv/bin/python -m pytest tests backend/app/testing -q
npm --prefix frontend test
```

Model benchmark execution also needs the testing package dependencies:

```bash
npm --prefix backend/app/testing ci
```

---

## 📊 Dataset

- **Source:** HyperFlow supports datasets declared by supported Python scripts and bundled demonstration examples. Example fixtures are in [`demo_fixtures/`](demo_fixtures/); they use standard scikit-learn datasets and local sample data.
- **Description:** There is no single project dataset because HyperFlow is a model workflow tool. A dataset’s features, target, and row count depend on the selected experiment.
- **Data pipeline:** Supply a supported script and, optionally, a UTF-8 CSV file through the model analysis interface. Dataset loading and splitting are configured per experiment; see the fixture documentation for runnable examples.

---

## 🧠 Model Architecture & Training

- **Algorithm:** HyperFlow is not one trained model. It analyzes and runs supported user scripts, including scikit-learn models and optional PyTorch or XGBoost examples.
- **Frameworks:** Python, scikit-learn, and optional PyTorch/XGBoost; the application uses FastAPI for the backend and React, Chakra UI, TypeScript, and Vite for the frontend.
- **Training process:** Training is defined by the selected model script. HyperFlow can run approved experiments, record measured validation and holdout metrics, compare configurations, and propose hyperparameter changes. There is no single global epoch count, loss function, or trained checkpoint.
- **Execution note:** Custom model contracts run with the backend user’s permissions and are not sandboxed. Only run code you trust; keep this capability disabled in public deployments.

---

## 📈 Evaluation & Results

HyperFlow records results per experiment rather than reporting one aggregate score for the application. Run a model to view its measured metrics and history in the app. Do not fill in example values as if they were project results.

| Metric | Training Set | Test / Holdout Set |
| :--- | :--- | :--- |
| Accuracy / R² | Per experiment | Per experiment |
| Precision / F1-score | Per experiment | Per experiment |
| Loss | Per model, when reported | Per model, when reported |

Charts, confusion matrices, and logs should be captured from an actual run and added under `assets/` before linking them here.

---

## 🧑‍💻 Git Workflow & Guidelines

1. **Branch for changes:** `git switch -c feature/your-feature`.
2. **Commit regularly:** use clear messages, such as `git commit -m "Add model evaluation checks"`.
3. **Update before publishing:** `git pull --rebase origin main`.
4. **Open a pull request:** review changes and checks before merging into `main`.

---

## Project Features

- AI code suggestions and error explanations through configured providers.
- Model analysis, approved model runs, experiment history, and hyperparameter proposals.
- Metric benchmarks and generated test suites.
- Shared workspaces, rooms, presence, invite links, and collaborative debugging.
- Performance summaries, configuration comparisons, and experiment trends.
- Ruff-backed static analysis and runtime issue capture.

## Repository Map

| Path | Purpose |
| --- | --- |
| `backend/app/ai/` | AI provider routes and suggestions |
| `backend/app/model/` | Model analysis and evaluation APIs |
| `backend/app/model_tuning/` | Experiments, tuning, and saved results |
| `backend/app/testing/` | Benchmark suite APIs and Jest runner |
| `backend/app/debugging/` | Static analysis and shared issues |
| `backend/app/live_collaboration/` | Real-time collaborative editing |
| `frontend/src/features/` | React application features |
| `demo_fixtures/` | Runnable examples and model contract template |
| `docs/` | Deployment and workflow documentation |
| `scripts/run-lan-demo.sh` | Local macOS LAN demo launcher |
| `vscode-extension/` | Local VS Code extension source |

## Known Limitations

- No public live demo URL or recorded walkthrough GIF is included yet; add both before final submission.
- The VS Code extension is a local development extension and is not published to the Visual Studio Marketplace.
- The LAN launcher is for a trusted local network, not public hosting.
- Shared-password deployment access and SQLite/WebSocket state are intended for a single-backend demo setup.
- PyTorch and XGBoost are optional; install `backend/requirements-ml-extras.txt` only when needed.
