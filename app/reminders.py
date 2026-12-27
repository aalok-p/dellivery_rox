from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.channels.base import OutboundMessage
from app.config import get_settings
from app.locales import render, resolve_locale
from app.messages import queue_reminder
from app.models import Case, Event
from app.state import CaseStatus, transition
from app.suppression import is_suppressed

@dataclass
class Reminder:
    case_id: str
    awb: str
    recipient_id: str | None
    locale: str
    text: str

@dataclass
class Handoff:
    case_id: str
    awb: str
    reason: str

async def find_due_reminders(session: AsyncSession, *, now: datetime | None = None, limit: int = 50) -> list[Case]:
    now = now or datetime.now(timezone.utc)
    cutoff = now - timedelta(minutes=get_settings().reminder_delay_minutes)
    result = await session.execute(
        select(Case)
        .where(
            Case.status == CaseStatus.AWAITING_REPLY.value,
            Case.bot_paused.is_(False),
            Case.contacted_at.is_not(None),
            Case.contacted_at <= cutoff,
        )
        .order_by(Case.contacted_at.asc())
        .limit(limit)
    )
    return list(result.scalars().all())


async def schedule_reminder(session: AsyncSession, case: Case) -> Reminder | None:
    if case.status != CaseStatus.AWAITING_REPLY.value:
        return None
    if await is_suppressed(session, case.customer_phone):
        await transition(
            session,
            case,
            CaseStatus.OPTED_OUT,
            actor="system",
            resolution="suppressed",
        )
        await session.commit()
        return None

    locale = resolve_locale(
        preferred_language=case.preferred_language or case.language
    )
    text = render(
        locale,
        "reminder",
        brand=case.brand or "your",
        awb=case.awb,
    )
    message = await queue_reminder(session, case, text, locale=locale)
    if message is None:
        return None

    await transition(
        session,
        case,
        CaseStatus.REMINDER_SENT,
        actor="bot",
        detail={"kind": "reminder"},
    )
    await session.commit()
    return Reminder(
        case_id=str(case.id),
        awb=case.awb,
        recipient_id=case.telegram_chat_id,
        locale=locale,
        text=text,
    )

async def run_reminders(session: AsyncSession, *, now: datetime | None = None, limit: int = 50) -> list[Reminder]:
    reminders: list[Reminder] = []
    for case in await find_due_reminders(session, now=now, limit=limit):
        reminder = await schedule_reminder(session, case)
        if reminder:
            reminders.append(reminder)
    return reminders

async def deliver_reminders(session: AsyncSession, channel, *, now: datetime | None = None, limit: int = 50) -> list[Reminder]:
    delivered: list[Reminder] = []
    for reminder in await run_reminders(session, now=now, limit=limit):
        if not reminder.recipient_id:
            continue
        await channel.send(
            reminder.recipient_id, OutboundMessage(text=reminder.text)
        )
        delivered.append(reminder)
    return delivered

async def find_no_reply_cases(session: AsyncSession, *, now: datetime | None = None, limit: int = 50) -> list[Case]:
    now = now or datetime.now(timezone.utc)
    cutoff = now - timedelta(minutes=get_settings().no_reply_delay_minutes)
    result = await session.execute(
        select(Case)
        .where(
            Case.status == CaseStatus.REMINDER_SENT.value,
            Case.bot_paused.is_(False),
            Case.updated_at <= cutoff,
        )
        .order_by(Case.updated_at.asc())
        .limit(limit)
    )
    return list(result.scalars().all())

async def handoff_no_reply(session: AsyncSession, case: Case) -> Handoff | None:
    if case.status != CaseStatus.REMINDER_SENT.value:
        return None
    await transition(
        session,
        case,
        CaseStatus.NO_REPLY,
        actor="system",
        resolution="no_reply",
    )
    session.add(
        Event(
            case_id=case.id,
            ndr_id=case.ndr_id,
            event_type="case.handoff",
            payload={
                "case_id": str(case.id),
                "awb": case.awb,
                "reason": "no_reply",
                "queue": "ops",
            },
        )
    )
    await session.commit()
    return Handoff(case_id=str(case.id), awb=case.awb, reason="no_reply")

async def run_no_reply_handoffs(session: AsyncSession, *, now: datetime | None = None, limit: int = 50) -> list[Handoff]:
    handoffs: list[Handoff] = []
    for case in await find_no_reply_cases(session, now=now, limit=limit):
        handoff = await handoff_no_reply(session, case)
        if handoff:
            handoffs.append(handoff)
    return handoffs
