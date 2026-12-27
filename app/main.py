import asyncio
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
from app.case_links import bind_telegram_chat, find_case_by_chat, resolve_case_token
from app.channels.base import OutboundMessage
from app.channels.telegram import get_telegram_channel
from app.orchestrator import handle_turn
from app.scheduler import run_loop, run_once
from app.state import CaseStatus
from app.case_links import bind_telegram_chat, find_case_by_chat, resolve_case_token
from app.channels.base import OutboundMessage
from app.channels.telegram import get_telegram_channel
from app.orchestrator import handle_turn
from app.state import CaseStatus

@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    app.state.settings = settings
    stop = asyncio.Event()
    task = None
    if settings.scheduler_enabled and settings.supabase_db_url.get_secret_value():
        task = asyncio.create_task(run_loop(stop, settings.scheduler_interval_seconds))
    app.state.scheduler_stop = stop
    app.state.scheduler_task = task
    yield
    stop.set()
    if task:
        task.cancel()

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


@app.post("/webhooks/telegram")
async def telegram_webhook(payload: dict[str, Any] = Body(...), session: AsyncSession = Depends(get_session)):
    channel = get_telegram_channel()
    inbound = channel.parse_inbound(payload)
    if not inbound:
        return {"status": "ignored"}

    case = None
    text = inbound.text
    if inbound.case_token:
        case = await resolve_case_token(session, inbound.case_token)
        if not case:
            return {"status": "ignored"}
        case = await bind_telegram_chat(session, case, inbound.sender_id)
        if case.status == CaseStatus.NEW.value:
            text = None
        else:
            return {"status": "linked", "case_id": str(case.id)}
    else:
        case = await find_case_by_chat(session, inbound.sender_id)

    if not case:
        return {"status": "ignored"}
    if text is None and not inbound.case_token:
        return {"status": "ignored"}

    result = await handle_turn(session, case, text)
    if result.reply:
        await channel.send(inbound.sender_id, OutboundMessage(text=result.reply))
    return {"status": "ok", "action": result.action, "case_id": str(case.id)}
