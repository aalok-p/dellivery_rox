from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from app.models import Case, Message

REMINDER_KIND = "reminder"

async def save_message(session: AsyncSession, case: Case, *, direction: str, sender: str, body: str, locale: str | None = None, kind: str = "reply") -> Message:
    message = Message(
        case_id=case.id,
        direction=direction,
        sender=sender,
        channel="telegram",
        locale=locale,
        body=body,
        kind=kind,
    )
    session.add(message)
    return message

async def save_inbound(session: AsyncSession, case: Case, body: str, locale: str | None = None) -> Message:
    return await save_message(
        session,
        case,
        direction="inbound",
        sender="customer",
        body=body,
        locale=locale,
        kind="reply",
    )

async def save_outbound(session: AsyncSession, case: Case,body: str,*, locale: str | None = None, sender: str = "bot", kind: str = "reply") -> Message:
    return await save_message(
        session,
        case,
        direction="outbound",
        sender=sender,
        body=body,
        locale=locale,
        kind=kind,
    )

async def count_messages(session: AsyncSession, case_id,*, direction: str | None = None, kind: str | None = None) -> int:
    query = select(func.count()).select_from(Message).where(Message.case_id == case_id)
    if direction:
        query = query.where(Message.direction == direction)
    if kind:
        query = query.where(Message.kind == kind)
    result = await session.execute(query)
    return int(result.scalar_one())

async def can_send_reminder(session: AsyncSession, case: Case) -> bool:
    sent = await count_messages(
        session, case.id, direction="outbound", kind=REMINDER_KIND
    )
    return sent < 1

async def queue_reminder(session: AsyncSession, case: Case, body: str, *,locale: str | None = None) -> Message | None:
    if not await can_send_reminder(session, case):
        return None
    return await save_outbound(
        session, case, body, locale=locale, sender="bot", kind=REMINDER_KIND
    )

async def list_messages(session: AsyncSession, case_id) -> list[Message]:
    result = await session.execute(
        select(Message)
        .where(Message.case_id == case_id)
        .order_by(Message.created_at.asc())
    )
    return list(result.scalars().all())
