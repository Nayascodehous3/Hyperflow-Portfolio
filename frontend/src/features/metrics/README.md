# Model metrics and visualization

This screen is part of the React frontend. It displays measured accuracy,
precision, recall, and F1 score; compares selected model configurations; and
shows saved experiment history and trends.

The screen reads `GET /api/experiments` through `src/api.ts`. The backend outline
is still a proposed contract, so confirm its final response fields with the
model evaluation owner. No example scores are hardcoded. If there are no
results, the interface shows a clear waiting state.
