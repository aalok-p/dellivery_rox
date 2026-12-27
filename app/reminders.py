from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.channels.base import OutboundMessage
from app.config import get_settings
from app.locales import render, resolve_locale
from app.messages import queue_reminder
from app.models import Case
from app.state import CaseStatus, transition
from app.suppression import is_suppressed

@dataclass
class Reminder:
    case_id: str
    awb: str
    recipient_id: str | None
    locale: str
    text: str

async def find_due_reminders(session: AsyncSession, *, now: datetime | None = None, limit: int = 50) -> list[Case]:
    now = now or datetime.now(timezone.utc)
    cutoff = now - timedelta(minutes=get_settings().reminder_delay_minutes)
    result = await session.execute(
        select(Case)
        .where(
            Case.status == CaseStatus.AWAITING_REPLY.value,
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
