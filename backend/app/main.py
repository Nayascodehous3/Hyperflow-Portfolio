from app.ai.router import router as ai_router
from app.debugging.routes import router as debugging_router
from app.model.api import router as model_router
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

app = FastAPI(title="HyperFlow Backend")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(model_router)
app.include_router(ai_router)
app.include_router(debugging_router)

@app.get("/")
def health_check():
    return {"status": "HyperFlow backend is running"}
