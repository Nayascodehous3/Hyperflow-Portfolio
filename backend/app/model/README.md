# Model training and optimization

**Owner:** Kaitlyn Pearson

Gradient Boosting experiment execution and adaptive hyperparameter search live here.

## Scope

- `GET /api/experiments` returns saved experiment history.
- `POST /api/experiments` trains one allowlisted Gradient Boosting classifier on
  scikit-learn's Wine dataset and saves actual measured metrics.
- `POST /api/experiments/optimize` performs repeated trials using an
  epsilon-greedy multi-armed bandit. The 20% exploration default tries alternate
  configurations; exploitation favors configurations with better historical
  reward for the selected objective.
- Runs use fixed stratified train, validation, and holdout partitions (60/20/20;
  split seeds 42 and 43). Automated candidates are ranked and rewarded only by
  validation accuracy/F1. After a search, only its validation-selected winner
  is refit on development data and evaluated on holdout. A one-off manual run
  receives its own holdout score.
- Validation accuracy, weighted precision/recall/F1, and weighted
  one-vs-rest ROC-AUC are recorded for each candidate. Holdout metrics are
  recorded only for the selected candidate. Older rows with holdout-only
  rewards remain visible but are excluded from future bandit decisions.
- The general `/model` script tuning workflow now also applies an
  epsilon-greedy feedback policy to comparable saved runs for any supported
  executable model. It uses validation scores only: exploitation favors the
  historically strongest configuration, exploration samples a less-tried
  prior configuration, and the selected policy context plus validation history
  are passed to the LLM to propose a new adjustment. The next approved run's
  validation reward is saved and informs later proposals. At cold start the
  LLM receives measured history and proposes the first candidate. Holdout
  scores are never used as tuning rewards. Set
  `HYPERFLOW_TUNING_EXPLORATION_RATE` to a value from 0 to 1; it defaults to
  0.2.
- The SQLite history is persisted at `backend/data/experiments.sqlite3` by
  default. Set `HYPERFLOW_EXPERIMENTS_DB` to use a different location.
- An optional LLM parameter proposal can seed a tuning run. It is recorded and
  scored like any other candidate; the proposal itself is never treated as a
  measured improvement.

Install the backend dependencies with `pip install -r backend/requirements.txt`.

Coordinate the response schema with `frontend/src/features/metrics/` before integration.
