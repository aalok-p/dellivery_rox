from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any
from fastapi import Body, Depends, FastAPI
from fastapi.responses import FileResponse
from sqlalchemy.ext.asyncio import AsyncSession
from app.config import get_settings
from app.console import router as console_router
from app.db import get_session
from app.ingest import ingest_ndr

@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    app.state.settings = settings
    yield

app = FastAPI(title="Dellivery rescue", lifespan=lifespan)
app.include_router(console_router)

CONSOLE_UI = Path(__file__).parent / "static" / "console.html"

@app.get("/health")
async def health():
    return {"status": "ok"}

@app.get("/ops", include_in_schema=False)
async def ops_console():
    return FileResponse(CONSOLE_UI)

@app.post("/webhooks/tms")
async def tms_webhook(payload: dict[str, Any] = Body(...), session: AsyncSession = Depends(get_session)):
    ndr = payload.get("data") or payload.get("ndr") or payload
    created = await ingest_ndr(session, ndr)
    return {"status": "ingested" if created else "duplicate"}
