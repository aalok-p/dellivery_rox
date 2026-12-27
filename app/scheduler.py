import asyncio
from typing import Any

from app.channels.telegram import get_telegram_channel
from app.db import get_session_factory
from app.poller import poll_once
from app.reminders import deliver_reminders, run_no_reply_handoffs
from app.writer import run_due


async def run_once() -> dict[str, Any]:
    summary: dict[str, Any] = {}
    async with get_session_factory()() as session:
        summary["poll"] = await poll_once(session)
    async with get_session_factory()() as session:
        reminders = await deliver_reminders(session, get_telegram_channel())
        summary["reminders"] = len(reminders)
    async with get_session_factory()() as session:
        handoffs = await run_no_reply_handoffs(session)
        summary["handoffs"] = len(handoffs)
    async with get_session_factory()() as session:
        outcomes = await run_due(session)
        summary["writes"] = [{"id": o.intent_id, "action": o.action, "status": o.status} for o in outcomes]
    return summary


async def run_loop(stop: asyncio.Event, interval_seconds: int = 60) -> None:
    while not stop.is_set():
        try:
            await run_once()
        except Exception:
            pass
        try:
            await asyncio.wait_for(stop.wait(), timeout=interval_seconds)
        except asyncio.TimeoutError:
            pass
