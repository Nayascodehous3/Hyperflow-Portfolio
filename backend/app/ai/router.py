import logging
import traceback

from anthropic import APIError as AnthropicAPIError
from fastapi import APIRouter, HTTPException
from openai import APITimeoutError as OpenAITimeoutError, APIError as OpenAIAPIError
from .schemas import (
    CodeSuggestionRequest, CodeSuggestionResponse, CodeCompletionRequest, CodeCompletionResponse,
    HyperparamRequest, HyperparamResponse,
    ErrorExplainRequest, ErrorExplainResponse,
    MetricsInterpretationRequest, MetricsInterpretationResponse,
)
from .ai_service import AIService

router = APIRouter(prefix="/ai", tags=["AI Assistant"])
logger = logging.getLogger(__name__)
ai_service = AIService()

@router.post("/suggest-code", response_model=CodeSuggestionResponse)
def suggest_code(req: CodeSuggestionRequest):
    try:
        return ai_service.get_code_suggestions(req)
    except OpenAITimeoutError as exc:
        logger.exception("OpenAI suggestion request timed out")
        raise HTTPException(
            status_code=504,
            detail=("OpenAI did not return a suggestion within 60 seconds. This usually means the provider "
                    "response was slow or the backend connection stalled. Try again; if it repeats, check "
                    "backend internet access and the provider status."),
        ) from exc
    except (AnthropicAPIError, OpenAIAPIError) as exc:
        provider = req.provider.title()
        logger.exception("AI provider request failed for %s", req.provider)
        raise HTTPException(
            status_code=502,
            detail=(f"{provider} could not complete the suggestion request "
                    f"({type(exc).__name__}). Check the backend API key and model setting, "
                    "then review the backend terminal for provider details."),
        ) from exc
    except Exception as exc:
        # Keep unexpected provider response/decoding errors visible to the UI
        # without returning request contents or credentials to the browser.
        logger.exception("AI suggestion processing failed for %s", req.provider)
        frame = traceback.extract_tb(exc.__traceback__)[-1]
        raise HTTPException(
            status_code=502,
            detail=(f"{req.provider.title()} returned a response HyperFlow could not process "
                    f"({type(exc).__name__} in {frame.name}, {frame.filename.rsplit('/', 1)[-1]}:{frame.lineno}). "
                    "Check the backend terminal for details."),
        ) from exc

@router.post("/complete-code", response_model=CodeCompletionResponse)
def complete_code(req: CodeCompletionRequest):
    return ai_service.complete_code(req)

@router.post("/recommend-hyperparams", response_model=HyperparamResponse)
def recommend_hyperparams(req: HyperparamRequest):
    try:
        return ai_service.recommend_hyperparameters(req)
    except (AnthropicAPIError, OpenAIAPIError) as exc:
        provider = "Claude" if ai_service.anthropic_client else "OpenAI"
        logger.exception("AI hyperparameter recommendation failed for %s", provider)
        raise HTTPException(
            status_code=502,
            detail=(f"{provider} could not complete the tuning recommendation "
                    f"({type(exc).__name__}). Check the backend API key and model setting, "
                    "then review the backend terminal for provider details."),
        ) from exc
    except Exception as exc:
        logger.exception("AI hyperparameter recommendation processing failed")
        frame = traceback.extract_tb(exc.__traceback__)[-1]
        raise HTTPException(
            status_code=502,
            detail=(f"The AI response could not be processed "
                    f"({type(exc).__name__} in {frame.name}, {frame.filename.rsplit('/', 1)[-1]}:{frame.lineno}). "
                    "Check the backend terminal for details."),
        ) from exc

@router.post("/explain-error", response_model=ErrorExplainResponse)
def explain_error(req: ErrorExplainRequest):
    return ai_service.explain_error(req)

@router.post("/interpret-metrics", response_model=MetricsInterpretationResponse)
def interpret_metrics(req: MetricsInterpretationRequest):
    try:
        return ai_service.interpret_metrics(req)
    except (AnthropicAPIError, OpenAIAPIError) as exc:
        logger.exception("AI metric interpretation failed for %s", req.provider)
        raise HTTPException(
            status_code=502,
            detail=(f"{req.provider.title()} could not interpret these metrics "
                    f"({type(exc).__name__}). Check the backend API key and model setting."),
        ) from exc
    except Exception as exc:
        logger.exception("AI metric interpretation processing failed")
        frame = traceback.extract_tb(exc.__traceback__)[-1]
        raise HTTPException(
            status_code=502,
            detail=(f"The AI response could not be processed "
                    f"({type(exc).__name__} in {frame.name}, {frame.filename.rsplit('/', 1)[-1]}:{frame.lineno})."),
        ) from exc
