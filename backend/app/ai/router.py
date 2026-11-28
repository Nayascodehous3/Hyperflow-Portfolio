from fastapi import APIRouter
from .schemas import (
    CodeSuggestionRequest, CodeSuggestionResponse,
    HyperparamRequest, HyperparamResponse,
    ErrorExplainRequest, ErrorExplainResponse,
)
from .ai_service import AIService

router = APIRouter(prefix="/ai", tags=["AI Assistant"])
ai_service = AIService()

@router.post("/suggest-code", response_model=CodeSuggestionResponse)
def suggest_code(req: CodeSuggestionRequest):
    return ai_service.get_code_suggestions(req)

@router.post("/recommend-hyperparams", response_model=HyperparamResponse)
def recommend_hyperparams(req: HyperparamRequest):
    return ai_service.recommend_hyperparameters(req)

@router.post("/explain-error", response_model=ErrorExplainResponse)
def explain_error(req: ErrorExplainRequest):
    return ai_service.explain_error(req)
