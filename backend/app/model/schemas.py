from math import isclose
from typing import Annotated, Any, Literal
from pydantic import BaseModel, ConfigDict, Field, model_validator


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Script(Input):
    file: str | None = None
    source: str | None = Field(default=None, max_length=1048576)

    @model_validator(mode="after")
    def one_input(self):
        if (self.file is None) == (self.source is None):
            raise ValueError("Supply exactly one of file or source")
        return self


class Upload(Input):
    filename: str = Field(max_length=120)
    base64: str = Field(max_length=2796204)


Percentage = Annotated[float, Field(strict=True, gt=0, lt=100, allow_inf_nan=False)]


class DatasetSplit(Input):
    train: Percentage
    validation: Percentage
    test: Percentage

    @model_validator(mode="after")
    def whole_dataset(self):
        if not isclose(self.train + self.validation + self.test, 100, rel_tol=0, abs_tol=1e-8):
            raise ValueError("Training, validation and test percentages must add up to 100%.")
        return self


class SplitPreview(Script):
    upload: Upload | None = None
    model_id: str | None = None
    split_override: DatasetSplit | None = None


class Baseline(SplitPreview):
    approved: Literal[True]
    trust_contract: bool = False
    metric: str | None = None
    benchmarks: dict[str, float] = Field(default_factory=dict)
    source_digest: str | None = None
    benchmark_suite_id: str | None = Field(default=None, max_length=128)


class Rerun(Baseline):
    proposal_id: str | None = None
    params: dict[str, Any] | None = None


class Recommend(Input):
    approved: bool = False


class Analysis(BaseModel):
    model_config = ConfigDict(extra="allow")
    models: list[dict[str, Any]]
    source_digest: str


class Comparison(BaseModel):
    parameter_changes: dict | None = None
    comparison_metric: str
    lineage_scores: dict[str, float | None]
    run_id: str
    baseline_run_id: str
    parent_run_id: str | None
    previous_best_run_id: str | None
    best_run_id: str
    primary_metric: str
    comparison: dict | None = None
    primary_vs_previous_best: str | None
    previous_best_validation: dict | None = None


class Summary(Comparison):
    dataset_split: dict | None = None
    benchmark: dict | None = None
    model_name: str
    source: str
    validation_metrics: dict[str, float] | None = None
    test_metrics: dict[str, float] | None = None
    hyperparameters: dict | None = None
    ai_response: dict | None = None
    duration_seconds: float
    benchmarks: dict


class Record(BaseModel):
    script_source: str | None = None
    model_config = ConfigDict(extra="allow")
    run_id: str
    run_code: str
    model_name: str
    dataset_id: str | None = None
    scope: str
    hyperparameters: dict
    validation_metrics: dict[str, float]
    test_metrics: dict[str, float]


class Proposal(BaseModel):
    proposal_id: str
    parent_run_id: str
    source_run_ids: list[str]
    recommended_params: dict
    resolved_params: dict
    reasoning: str
    expected_impact: str
    demo_mode: bool = False
    provider: str | None = None
    policy_context: dict[str, Any] = Field(default_factory=dict)


class Preview(BaseModel):
    provider_payload: dict
    source_run_ids: list[str]


class ListItem(BaseModel):
    dataset_split: dict | None = None
    hyperparameters: dict[str, Any] = Field(default_factory=dict)
    test_metrics: dict[str, float] = Field(default_factory=dict)
    benchmark: dict | None = None
    dataset: dict | None = None
    directions: dict[str, str] = Field(default_factory=dict)
    best_metrics: list[str]
    ranking_metric: str
    comparison_scope: str
    is_best: bool
    duration_seconds: float
    run_id: str
    run_code: str
    parent_run_id: str | None
    timestamp: str
    source: str
    model_name: str
    scope: str
    dataset_id: str | None = None
    primary_metric: str
    validation_metrics: dict[str, float]


class ExperimentRequest(BaseModel):
    model_name: Literal["GradientBoostingClassifier"] = "GradientBoostingClassifier"
    dataset_ref: Literal["wine"] = "wine"
    hyperparameters: dict[str, Any] = Field(default_factory=dict)
    evaluation: dict[str, Any] = Field(default_factory=dict)
    objective: Literal["accuracy", "f1_score"] = "accuracy"


class OptimizationRequest(BaseModel):
    model_name: Literal["GradientBoostingClassifier"] = "GradientBoostingClassifier"
    dataset_ref: Literal["wine"] = "wine"
    trials: int = Field(default=5, ge=1, le=20)
    objective: Literal["accuracy", "f1_score"] = "accuracy"
    exploration_rate: float = Field(default=0.2, ge=0, le=1)
    suggested_params: dict[str, Any] | None = None


class ModelMetrics(BaseModel):
    accuracy: float
    precision: float
    recall: float
    f1_score: float
    roc_auc: float


class ExperimentResponse(BaseModel):
    id: str
    created_at: str
    model_name: str
    dataset_name: str
    status: str
    hyperparameters: dict[str, Any]
    # `metrics` are final holdout scores. During a search only the selected
    # best candidate has these; all candidates have validation scores.
    metrics: dict[str, float] = Field(default_factory=dict)
    validation_metrics: dict[str, float] = Field(default_factory=dict)
    objective: str
    reward: float
    optimizer_strategy: str | None = None


class OptimizationResponse(BaseModel):
    runs: list[ExperimentResponse]
    best_run: ExperimentResponse
    objective: str
    policy: str
    exploration_rate: float
    trials_completed: int
