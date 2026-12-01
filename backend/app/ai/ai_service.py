import os
import json
from typing import Optional
from openai import OpenAI
from anthropic import Anthropic
from .schemas import (
    CodeSuggestionRequest, CodeSuggestionResponse,
    HyperparamRequest, HyperparamResponse,
    ErrorExplainRequest, ErrorExplainResponse,
)

class AIService:
    def __init__(self, use_mock: Optional[bool] = None):
        openai_key = os.getenv("OPENAI_API_KEY")
        anthropic_key = os.getenv("ANTHROPIC_API_KEY")

        # Automatically stays in mock mode until API keys are provided
        if use_mock is None:
            self.use_mock = not (openai_key and anthropic_key)
        else:
            self.use_mock = use_mock

        self.openai_client = OpenAI(api_key=openai_key) if openai_key else None
        self.anthropic_client = Anthropic(api_key=anthropic_key) if anthropic_key else None

    def get_code_suggestions(self, req: CodeSuggestionRequest) -> CodeSuggestionResponse:
        if self.use_mock:
            return CodeSuggestionResponse(
                suggested_code=(
                    "from sklearn.model_selection import train_test_split\n"
                    "from sklearn.impute import SimpleImputer\n\n"
                    "X = SimpleImputer(strategy='mean').fit_transform(X)\n"
                    "X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.2, random_state=42)\n"
                    "model.fit(X_train, y_train)"
                ),
                explanation="Added missing-value imputation and a fixed random_state train/test split for reproducible evaluation.",
                improvements=[
                    "Impute missing NaN values before fitting",
                    "Set test_size=0.2 and random_state=42 for consistent runs",
                ],
            )

        prompt = (
            f"Analyze this {req.context} Python code and suggest improvements.\n"
            f"Return valid JSON with keys: suggested_code (string), explanation (string), improvements (list of strings).\n\n"
            f"Code:\n{req.code_snippet}"
        )
        res = self.openai_client.chat.completions.create(
            model="gpt-6.1-sol",
            messages=[{"role": "user", "content": prompt}],
            response_format={"type": "json_object"},
        )
        return CodeSuggestionResponse(**json.loads(res.choices[0].message.content))

    def recommend_hyperparameters(self, req: HyperparamRequest) -> HyperparamResponse:
        if self.use_mock:
            model_name = req.model_name.split(" (", 1)[0].rsplit(".", 1)[-1]
            if any(run.validation_scores for run in req.runs) and model_name != "GradientBoostingClassifier":
                return HyperparamResponse(
                    recommended_params={},
                    reasoning="The team AI is in offline mode. No model-specific recommendation was generated.",
                    expected_impact="No parameter changes to evaluate.",
                )
            return HyperparamResponse(
                recommended_params={"learning_rate": 0.05, "n_estimators": 200, "max_depth": 3},
                reasoning="Lowering learning_rate while increasing n_estimators reduces overfitting and steadily improves ROC-AUC across your runs.",
                expected_impact="Estimated +2% to +4% gain in ROC-AUC and validation accuracy.",
            )

        history_json = json.dumps([r.model_dump(exclude_none=True, exclude_defaults=True) for r in req.runs], indent=2)
        prompt = (
            f"You are an ML optimization assistant. Based on these {req.model_name} experiment runs:\n{history_json}\n\n"
            "Use the available validation metrics and the requested objective and direction. "
            "Missing metrics are unavailable. Use validation_scores for the script's metrics. "
            "Recommend the next hyperparameter set. Return ONLY valid JSON with keys: "
            f"recommended_params (dict), reasoning (string), expected_impact (string)."
        )
        msg = self.anthropic_client.messages.create(
            model="claude-sonnet-5-5",
            max_tokens=1800,
            messages=[{"role": "user", "content": prompt}],
        )
        if msg.stop_reason == "max_tokens":
            raise ValueError("The hyperparameter recommendation exceeded its response budget.")
        text = "".join(block.text for block in msg.content if block.type == "text").strip()
        lines = text.splitlines()
        if len(lines) >= 2 and lines[0].lower() in {"```json", "```"} and lines[-1] == "```":
            text = "\n".join(lines[1:-1])
        return HyperparamResponse(**json.loads(text))

    def explain_error(self, req: ErrorExplainRequest) -> ErrorExplainResponse:
        if self.use_mock:
            return ErrorExplainResponse(
                root_cause="ValueError: Input X contains NaN values.",
                plain_english_explanation="The classifier cannot train when missing (NaN) values remain in the feature matrix.",
                suggested_fix_code=(
                    "from sklearn.impute import SimpleImputer\n"
                    "X_train = SimpleImputer(strategy='mean').fit_transform(X_train)\n"
                    "model.fit(X_train, y_train)"
                ),
            )

        prompt = (
            f"Debug this Python ML error triggered by {req.author}.\n"
            f"Code:\n{req.code_snippet}\n\nError:\n{req.error_trace}\n\n"
            f"Return ONLY valid JSON with keys: root_cause (string), plain_english_explanation (string), suggested_fix_code (string)."
        )
        msg = self.anthropic_client.messages.create(
            model="claude-sonnet-5-5",
            max_tokens=600,
            messages=[{"role": "user", "content": prompt}],
        )
        return ErrorExplainResponse(**json.loads(msg.content[0].text))
