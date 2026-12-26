import re
from datetime import datetime
from sqlalchemy import DateTime, String, select, text
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Mapped, mapped_column

from app.models import Base
from app.privacy import hash_phone

STOP_PATTERNS = [
    r"\bstop\b",
    r"\bunsubscribe\b",
    r"\bdnd\b",
    r"मत\s*भेज",
    r"बंद\s*कर",
    r"संदेश\s*मत",
    r"நிறுத்த",
    r"செய்தி\s*வேண்டாம்",
]

class Suppression(Base):
    __tablename__ = "suppression"

    phone_hash: Mapped[str] = mapped_column(String, primary_key=True)
    reason: Mapped[str | None] = mapped_column(String)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("now()")
    )

def is_stop_message(text: str) -> bool:
    lowered = text.lower().strip()
    return any(re.search(pattern, lowered, flags=re.IGNORECASE) for pattern in STOP_PATTERNS)

def suppression_key(phone: str | None) -> str:
    return hash_phone(phone)

async def is_suppressed(session: AsyncSession, phone: str | None) -> bool:
    key = suppression_key(phone)
    result = await session.execute(
        select(Suppression.phone_hash).where(Suppression.phone_hash == key)
    )
    return result.scalar_one_or_none() is not None

async def suppress_phone(session: AsyncSession, phone: str | None, reason: str = "stop") -> str:
    key = suppression_key(phone)
    row = pg_insert(Suppression).values(phone_hash=key, reason=reason)
    row = row.on_conflict_do_nothing(index_elements=["phone_hash"])
    await session.execute(row)
    return key
