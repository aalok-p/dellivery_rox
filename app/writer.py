from dataclasses import dataclass
from typing import Any
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from app.models import WriteIntent
from app.outbox import claim, mark_confirmed, mark_failed
from app.pincode import check_pincode
from app.tms import TmsError, get_tms_client

@dataclass
class WriteOutcome:
    intent_id: str
    action: str
    status: str
    response: dict[str, Any] | None = None
    error: str | None = None

async def lock_awb(session: AsyncSession, awb: str) -> None:
    await session.execute(
        select(func.pg_advisory_xact_lock(func.hashtextextended(awb, 0)))
    )

async def dispatch(intent: WriteIntent) -> dict[str, Any]:
    tms = get_tms_client()
    payload = intent.payload or {}
    if intent.action == "reattempt":
        return await tms.schedule_reattempt(
            intent.awb,
            date=payload["date"],
            slot=payload["slot"],
            note=payload.get("note"),
            idempotency_key=intent.idempotency_key,
        )
    if intent.action == "address":
        if not all(payload.get(key) for key in ("line1", "landmark", "city", "pincode")):
            raise ValueError("address write requires line1, landmark, city and pincode")
        check = await check_pincode(payload["pincode"])
        if not check.ok:
            raise ValueError(f"pincode {payload['pincode']} is not serviceable")
        return await tms.update_address(
            intent.awb,
            line1=payload["line1"],
            landmark=payload["landmark"],
            city=payload["city"],
            pincode=payload["pincode"],
            idempotency_key=intent.idempotency_key,
        )
    if intent.action == "prepaid":
        return await tms.set_prepaid(
            intent.awb, idempotency_key=intent.idempotency_key
        )
    if intent.action == "rto":
        return await tms.mark_rto(
            intent.awb,
            reason=payload.get("reason", "customer_refused"),
            idempotency_key=intent.idempotency_key,
        )
    if intent.action == "opt_out":
        return await tms.opt_out(
            intent.awb, idempotency_key=intent.idempotency_key
        )
    raise ValueError(f"write action {intent.action} is not implemented yet")

async def execute_intent(session: AsyncSession, intent: WriteIntent) -> WriteOutcome:
    if intent.status in {"confirmed", "reconciled"}:
        return WriteOutcome(
            intent_id=str(intent.id),
            action=intent.action,
            status=intent.status,
            response=intent.tms_response,
        )

    await lock_awb(session, intent.awb)
    await claim(session, intent)
    try:
        response = await dispatch(intent)
    except TmsError as exc:
        await mark_failed(session, intent, str(exc))
        await session.commit()
        return WriteOutcome(
            intent_id=str(intent.id),
            action=intent.action,
            status="failed",
            error=str(exc),
        )

    await mark_confirmed(session, intent, response)
    await session.commit()
    return WriteOutcome(
        intent_id=str(intent.id),
        action=intent.action,
        status="confirmed",
        response=response,
    )
