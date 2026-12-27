from uuid import UUID
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.models import Case
from app.tokens import sign_case_token, verify_case_token

def make_case_link(bot_username: str, case_id: str) -> str:
    token = sign_case_token(case_id)
    return f"https://t.me/{bot_username}?start={token}"

async def resolve_case_token(session: AsyncSession, token: str) -> Case | None:
    case_id = verify_case_token(token)
    if not case_id:
        return None
    result = await session.execute(select(Case).where(Case.id == UUID(case_id)))
    return result.scalar_one_or_none()

async def bind_telegram_chat(session: AsyncSession, case: Case, chat_id: str) -> Case:
    case.telegram_chat_id = str(chat_id)
    await session.commit()
    await session.refresh(case)
    return case

async def find_case_by_chat(session: AsyncSession, chat_id: str) -> Case | None:
    result = await session.execute(
        select(Case)
        .where(Case.telegram_chat_id == str(chat_id))
        .order_by(Case.updated_at.desc())
        .limit(1)
    )
    return result.scalar_one_or_none()
