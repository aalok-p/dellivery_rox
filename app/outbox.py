import hashlib
import json
from datetime import datetime, timezone
from typing import Any
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.models import WriteIntent

MAX_ATTEMPTS = 5
STALE_SENDING_SECONDS = 60


def retry_delay(attempts: int) -> float:
    return min(300.0, 5.0 * (2 ** max(0, attempts - 1)))


def is_due(intent: WriteIntent, now: datetime | None = None) -> bool:
    now = now or datetime.now(timezone.utc)
    updated = intent.updated_at or now
    if updated.tzinfo is None:
        updated = updated.replace(tzinfo=timezone.utc)
    if intent.status == "pending":
        return intent.attempts == 0
    if intent.status == "failed":
        if intent.attempts >= MAX_ATTEMPTS:
            return False
        return (now - updated).total_seconds() >= retry_delay(intent.attempts)
    if intent.status == "sending":
        return (now - updated).total_seconds() >= STALE_SENDING_SECONDS
    return False


async def list_due(
    session: AsyncSession, *, limit: int = 20, now: datetime | None = None
) -> list[WriteIntent]:
    result = await session.execute(
        select(WriteIntent)
        .where(WriteIntent.status.in_(["pending", "failed", "sending"]))
        .order_by(WriteIntent.updated_at.asc())
        .limit(limit)
    )
    return [intent for intent in result.scalars().all() if is_due(intent, now)]


def make_idempotency_key(awb: str, action: str, payload: dict[str, Any]) -> str:
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    raw = f"{awb}|{action}|{canonical}".encode()
    return f"dellivery-{hashlib.sha256(raw).hexdigest()}"

async def find_active(session: AsyncSession, awb: str, action: str) -> WriteIntent | None:
    result = await session.execute(
        select(WriteIntent)
        .where(
            WriteIntent.awb == awb,
            WriteIntent.action == action,
            WriteIntent.status.in_(["pending", "sending"]),
        )
        .order_by(WriteIntent.created_at.desc())
        .limit(1)
    )
    return result.scalar_one_or_none()


async def find_by_key(session: AsyncSession, idempotency_key: str)-> WriteIntent | None:
    result = await session.execute(
        select(WriteIntent).where(WriteIntent.idempotency_key == idempotency_key)
    )
    return result.scalar_one_or_none()


async def enqueue(session: AsyncSession, *, case_id, awb: str, action: str,payload: dict[str, Any]) -> WriteIntent:
    key = make_idempotency_key(awb, action, payload)
    existing = await find_by_key(session, key)
    if existing:
        return existing
    active = await find_active(session, awb, action)
    if active:
        return active

    intent = WriteIntent(
        case_id=case_id,
        awb=awb,
        action=action,
        payload=payload,
        idempotency_key=key,
        status="pending",
        attempts=0,
    )
    session.add(intent)
    await session.flush()
    return intent

async def claim(session: AsyncSession, intent: WriteIntent) -> bool:
    intent.status = "sending"
    intent.attempts += 1
    intent.updated_at = datetime.now(timezone.utc)
    await session.flush()
    return True

async def mark_confirmed(session: AsyncSession, intent: WriteIntent, response: dict[str, Any]) -> WriteIntent:
    intent.status = "confirmed"
    intent.tms_response = response
    intent.last_error = None
    intent.updated_at = datetime.now(timezone.utc)
    await session.flush()
    return intent

async def mark_failed(session: AsyncSession, intent: WriteIntent, error: str)-> WriteIntent:
    intent.status = "failed"
    intent.last_error = error
    intent.updated_at = datetime.now(timezone.utc)
    await session.flush()
    return intent

async def mark_reconciled(session: AsyncSession, intent: WriteIntent, response: dict[str, Any]) -> WriteIntent:
    intent.status = "reconciled"
    intent.tms_response = response
    intent.last_error = None
    intent.updated_at = datetime.now(timezone.utc)
    await session.flush()
    return intent
