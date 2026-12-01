from fastapi import APIRouter, HTTPException, Query

from .optimizer import list_experiments, optimize, run_experiment
from .schemas import ExperimentRequest, ExperimentResponse, OptimizationRequest, OptimizationResponse

router = APIRouter(prefix="/api/experiments", tags=["Model experiments and tuning"])


@router.get("", response_model=list[ExperimentResponse])
def get_experiments(limit: int = Query(default=200, ge=1, le=1000)):
    return list_experiments(limit)


@router.post("", response_model=ExperimentResponse)
def create_experiment(request: ExperimentRequest):
    try:
        return run_experiment(request.hyperparameters, request.objective)
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error


@router.post("/optimize", response_model=OptimizationResponse)
def optimize_experiments(request: OptimizationRequest):
    try:
        return optimize(
            trials=request.trials,
            objective=request.objective,
            exploration_rate=request.exploration_rate,
            suggested_params=request.suggested_params,
        )
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
