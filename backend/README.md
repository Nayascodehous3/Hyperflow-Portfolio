# Backend

Implement the FastAPI service, model workflows, AI adapters, persistence, and real-time collaboration here.

## Feature owners

- Model training, experiment runs, hyperparameter optimization, and automated checks: `app/model/` (Kaitlyn Pearson)
- AI code suggestions and error explanations: `app/ai/` (Taniyah P)
- Shared debugging issues and discussion events: `app/debugging/` (Anaya Efferson)
- Coordinate API shapes with the React frontend before integration.

Use environment variables for provider keys and keep generated databases and local data out of Git. The FastAPI application in this folder implements the model workflows, AI services, persistence, and real-time collaboration.

For local AI configuration, copy `.env.example` to `.env`. `AI_MODE=mock` makes AI features return clearly labeled setup/demo responses without provider calls. Set `AI_MODE=live` and configure `OPENAI_API_KEY` or `ANTHROPIC_API_KEY` in the backend environment to use a live provider. OpenAI requests have a bounded 60-second timeout for longer code suggestions; Claude requests use 30 seconds. Provider calls do not retry automatically. The key stays in the backend and is never read from frontend settings.

The metrics page can also request an AI interpretation of the latest saved holdout scores. That request sends the selected run's model name, dataset label, split, and measured scores; it does not send source code.
