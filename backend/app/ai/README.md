# AI services

**Owner:** Taniyah P

Build a reusable server-side AI service for code suggestions and error explanations.

## Scope

- Integrate OpenAI and Anthropic Claude behind a consistent interface.
- Provide code completion and machine-learning improvement suggestions.
- Explain actual errors reported by the debugging workflow.
- Keep provider API keys in backend environment variables; never expose them in the frontend or commit them.

## OpenAI setup and personalization

For live OpenAI suggestions and inline completions, set `OPENAI_API_KEY` in the
environment that launches FastAPI, then restart the backend. Code suggestions
use a bounded 60-second provider timeout; inline completions use the SDK default.
OpenAI requests use
the Responses API and default to `gpt-6.2-sol`; set `OPENAI_MODEL` to override
the model without changing code. Never put the key in a `VITE_*` variable or
frontend file.

HyperFlow personalizes prompts with the detected model family, framework, ML
task, code near the cursor, relevant imports, current code, recent chat turns,
and (for tuning) measured experiment history. Inline completion requests use
framework-specific guidance for scikit-learn, PyTorch, TensorFlow/Keras, and
XGBoost. The AI Assistant sends the current editor code only when the user
submits a chat message. When concrete improvements are available, the assistant
returns a complete file proposal with an **Add improvements** action; selecting
it replaces the editor contents. Inline continuations are shown as ghost text
and inserted only when the user accepts with Tab.

This is prompt-based personalization, not provider-model fine-tuning. No
fine-tuning dataset or training job is configured in this project. Real
fine-tuning would require preparing and evaluating a provider-compatible
training dataset, a provider account/model that supports fine-tuning, and a
separate training workflow.
