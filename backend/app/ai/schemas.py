from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, Field

# 1. Code Suggestions
class ChatTurn(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=12000)

class CodeSuggestionRequest(BaseModel):
    code_snippet: str = Field(max_length=1048576)
    context: Optional[str] = Field(default="Python ML code", max_length=12000)
    user_message: Optional[str] = Field(default=None, max_length=4000)
    conversation: List[ChatTurn] = Field(default_factory=list, max_length=16)
    provider: str = "openai"

class CodeCompletionRequest(BaseModel):
    code_snippet: str = Field(max_length=1048576)
    cursor_offset: int
    model_family: Optional[str] = "machine learning model"
    framework: Optional[str] = "Python ML"
    task_type: Optional[str] = "unknown"
    provider: str = "openai"

class CodeCompletionResponse(BaseModel):
    completion: str
    provider: str
    available: bool = True
    message: Optional[str] = None

class CodeSuggestionResponse(BaseModel):
    assistant_message: str = ""
    suggested_code: str = ""
    explanation: str = ""
    improvements: List[str] = Field(default_factory=list)
    provider: str = "openai"
    demo_mode: bool = False

# 2. Hyperparameter Recommendations
class ExperimentRun(BaseModel):
    run_id: int
    hyperparameters: Dict[str, Any]
    # Model tuning supports classifiers and regressors with different metric sets.
    validation_scores: Dict[str, float] = Field(default_factory=dict)
    accuracy: Optional[float] = None
    precision: Optional[float] = None
    recall: Optional[float] = None
    roc_auc: Optional[float] = None

class HyperparamRequest(BaseModel):
    model_name: str = "GradientBoostingClassifier"
    runs: List[ExperimentRun]
    policy_context: Optional[Dict[str, Any]] = None

class HyperparamResponse(BaseModel):
    recommended_params: Dict[str, Any]
    reasoning: str
    expected_impact: str
    demo_mode: bool = False
    provider: Optional[str] = None

# 3. Collaborative Error Explanation
class ErrorExplainRequest(BaseModel):
    code_snippet: str
    error_trace: str
    author: Optional[str] = "Teammate"

class ErrorExplainResponse(BaseModel):
    root_cause: str
    plain_english_explanation: str
    suggested_fix_code: str

class MetricsInterpretationRequest(BaseModel):
    provider: str = "openai"
    model_name: Optional[str] = None
    metrics: Dict[str, float] = Field(min_length=1)
    evaluation_context: Optional[str] = Field(default=None, max_length=4000)

class MetricsInterpretationResponse(BaseModel):
    explanation: str
    limitations: List[str] = Field(default_factory=list)
    improvements: List[str] = Field(default_factory=list)
    provider: str
    mode: Literal["live", "mock", "unavailable"]
