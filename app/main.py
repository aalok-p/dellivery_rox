from contextlib import asynccontextmanager
from fastapi import FastAPI
from app.config import get_settings

@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    app.state.settings = settings
    yield

app = FastAPI(title="Dellivery rescue", lifespan=lifespan)

@app.get("/health")
async def health():
    return {"status": "ok"}
