from typing import Any, Dict, List, Optional
from pydantic import BaseModel

# 1. Code Suggestions
class CodeSuggestionRequest(BaseModel):
    code_snippet: str
    context: Optional[str] = "Scikit-learn machine learning pipeline"

class CodeSuggestionResponse(BaseModel):
    suggested_code: str
    explanation: str
    improvements: List[str]

# 2. Hyperparameter Recommendations
class ExperimentRun(BaseModel):
    run_id: int
    hyperparameters: Dict[str, Any]
    accuracy: float
    precision: float
    recall: float
    roc_auc: float

class HyperparamRequest(BaseModel):
    model_name: str = "GradientBoostingClassifier"
    runs: List[ExperimentRun]

class HyperparamResponse(BaseModel):
    recommended_params: Dict[str, Any]
    reasoning: str
    expected_impact: str

# 3. Collaborative Error Explanation
class ErrorExplainRequest(BaseModel):
    code_snippet: str
    error_trace: str
    author: Optional[str] = "Teammate"

class ErrorExplainResponse(BaseModel):
    root_cause: str
    plain_english_explanation: str
    suggested_fix_code: str
