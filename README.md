# HyperFlow

HyperFlow is a prototype AI-assisted development environment for machine learning teams. It brings together code assistance, model training and evaluation, experiment comparisons, automated checks, and collaborative debugging.

## Project goal

Demonstrate an end-to-end machine learning workflow using a real Gradient Boosting Classifier and dataset. Results shown in the app should come from actual model runs and tests.

## Proposed stack

- **Frontend:** React, Chakra UI, Jest
- **IDE integration:** Visual Studio Code Extension API
- **Backend:** Python, FastAPI, WebSockets
- **Modeling:** scikit-learn GradientBoostingClassifier
- **Storage:** SQLite
- **Code analysis:** Ruff
- **AI assistance:** OpenAI API and Anthropic Claude API

## Team ownership

| Owner | Area | Initial responsibility |
| --- | --- | --- |
| Leah Brown | Frontend and UI | Dashboard, navigation, editor layout, reusable UI components |
| Taniyah P | AI integration | OpenAI and Claude services, code suggestions, error explanations |
| Kaitlyn Pearson | Testing and optimization | Jest setup, model training/evaluation, hyperparameter experiments |
| Mikayla Brown | Metrics and visualization | Performance charts, configuration comparisons, experiment history |
| Anaya Efferson | Debugging and integration | Error display, shared issues/comments, integration testing |

## Suggested repository layout

```text
frontend/             React and Chakra UI app
backend/              FastAPI service and ML workflow
vscode-extension/     VS Code extension
docs/                 API contracts and project decisions
```

## Getting started

The implementation is not scaffolded yet. First agree on the dataset and API contracts, then initialize each application under the folders above. See [docs/api-contracts.md](docs/api-contracts.md) for a starting contract proposal.

## Development agreements

- Use feature branches and pull requests so teammates can review changes.
- Keep API keys in local environment variables; never commit secrets.
- Report metrics from actual model evaluations, not hardcoded demo values.
- Add or update automated checks with each feature.
- Record incomplete requirements before the final presentation.

## Proposed demo workflow

1. Open a model file in VS Code and request an AI code suggestion.
2. Train the Gradient Boosting Classifier on the team's selected dataset.
3. Show measured metrics, optimize hyperparameters, and compare runs.
4. Run automated checks, introduce an error, and demonstrate its explanation.
5. Share the debugging issue between two sessions, fix it, and rerun the workflow.

## Project status

Planning and repository setup. Dataset, API details, milestones, and model thresholds need team agreement.
