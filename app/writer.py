from dataclasses import dataclass
from typing import Any
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from app.models import WriteIntent
from app.outbox import (
    MAX_ATTEMPTS,
    claim,
    list_due,
    mark_confirmed,
    mark_failed,
    mark_reconciled,
)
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
    except (TmsError, ValueError) as exc:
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

def action_landed(intent: WriteIntent, shipment: dict[str, Any]) -> bool:
    payload = intent.payload or {}
    if intent.action == "reattempt":
        scheduled = shipment.get("reattempt") or {}
        if scheduled.get("date") == payload.get("date") and scheduled.get(
            "slot"
        ) == payload.get("slot"):
            return True
        return (
            shipment.get("reattempt_date") == payload.get("date")
            and shipment.get("reattempt_slot") == payload.get("slot")
        )
    if intent.action == "address":
        address = shipment.get("address") or {}
        return all(
            address.get(key) == payload.get(key)
            for key in ("line1", "landmark", "city", "pincode")
        )
    if intent.action == "prepaid":
        return str(shipment.get("payment_mode", "")).upper() == "PREPAID"
    if intent.action == "rto":
        status = str(shipment.get("status", "")).upper()
        return status.startswith("RTO") or bool(shipment.get("rto"))
    if intent.action == "opt_out":
        return bool(
            shipment.get("opt_out")
            or shipment.get("do_not_contact")
            or shipment.get("suppressed")
        )
    return False

async def reconcile_intent(session: AsyncSession, intent: WriteIntent) -> WriteOutcome:
    tms = get_tms_client()
    await lock_awb(session, intent.awb)
    try:
        shipment = await tms.get_shipment(intent.awb)
    except TmsError as exc:
        await mark_failed(session, intent, str(exc))
        await session.commit()
        return WriteOutcome(
            intent_id=str(intent.id),
            action=intent.action,
            status="failed",
            error=str(exc),
        )

    if action_landed(intent, shipment):
        await mark_reconciled(session, intent, shipment)
        await session.commit()
        return WriteOutcome(
            intent_id=str(intent.id),
            action=intent.action,
            status="reconciled",
            response=shipment,
        )
    error = (
        "not found in TMS after max attempts"
        if intent.attempts >= MAX_ATTEMPTS
        else "not found in TMS; will retry"
    )
    await mark_failed(session, intent, error)
    await session.commit()
    return WriteOutcome(
        intent_id=str(intent.id),
        action=intent.action,
        status="failed",
        error=error,
    )

async def run_due(session: AsyncSession, *, limit: int = 20) -> list[WriteOutcome]:
    outcomes: list[WriteOutcome] = []
    for intent in await list_due(session, limit=limit):
        if intent.status == "sending":
            outcome = await reconcile_intent(session, intent)
        else:
            outcome = await execute_intent(session, intent)
        outcomes.append(outcome)
    return outcomes
