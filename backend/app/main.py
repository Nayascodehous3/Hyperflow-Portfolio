import os

from app.ai.router import router as ai_router
from app.debugging.collaboration import router as collaboration_router
from app.debugging.live_analysis import router as live_analysis_router
from app.debugging.routes import (
    router as debugging_router,
    static_analysis_router,
)
from app.model.api import router as model_router
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.live_collaboration.routes import http_router as live_collaboration_http_router
from app.live_collaboration.routes import websocket_router as live_collaboration_websocket_router
from app.model.router import router as experiment_router
from app.testing.api import router as testing_router
from app.demo_auth import DemoAccessMiddleware, router as demo_auth_router, validate_auth_configuration

app = FastAPI(title="HyperFlow Backend")
validate_auth_configuration()

app.add_middleware(
    CORSMiddleware,
    allow_origins=[origin.strip() for origin in os.getenv("HYPERFLOW_ALLOWED_ORIGINS", "*").split(",") if origin.strip()],
    allow_methods=["*"],
    allow_headers=["*"],
)
app.add_middleware(DemoAccessMiddleware)
app.include_router(demo_auth_router)

app.include_router(model_router)
app.include_router(testing_router)
app.include_router(experiment_router)
app.include_router(ai_router)
app.include_router(debugging_router)
app.include_router(live_analysis_router)
app.include_router(collaboration_router)
app.include_router(live_collaboration_http_router)
app.include_router(live_collaboration_websocket_router)
app.include_router(static_analysis_router)

@app.get("/")
def health_check():
    return {"status": "HyperFlow backend is running"}
