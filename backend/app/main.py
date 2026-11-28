from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.ai.router import router as ai_router

app = FastAPI(title="HyperFlow Backend")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(ai_router)

@app.get("/")
def health_check():
    return {"status": "HyperFlow backend is running"}
