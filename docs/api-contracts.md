# Initial API contract proposal

These endpoints are placeholders for team discussion. Confirm request and response details before implementation.

## Model experiments

- `POST /api/experiments` — train a model with a dataset reference and hyperparameters; return an experiment ID and measured metrics.
- `GET /api/experiments` — list saved experiments for history and comparison.
- `GET /api/experiments/{experiment_id}` — retrieve configuration, status, and metrics.

Suggested metrics: accuracy, precision, recall, and F1 score. Include the evaluation split or strategy with every run so comparisons are interpretable.

## AI assistance

- `POST /api/assistant/suggestions` — submit code context and receive a suggestion.
- `POST /api/assistant/explanations` — submit an error and relevant code context for an explanation.

Provider credentials belong on the server and must be loaded from environment variables.

## Collaborative debugging

- `POST /api/issues` — create a shared debugging issue.
- `GET /api/issues` — list issues and their resolution state.
- `PATCH /api/issues/{issue_id}` — update status or discussion metadata.
- WebSocket channel — broadcast issue, comment, and status updates to connected team sessions.

## Decisions for the team

- Dataset and licensing/source
- Train/test split and reproducibility policy
- Metric thresholds for automated checks
- Authentication and team access model
- Persistence schema and experiment retention
- WebSocket event format
