from dataclasses import dataclass, field
from typing import Any
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.extraction import Extraction, extract
from app.locales import render, resolve_locale
from app.messages import save_message
from app.models import Case, Event
from app.outbox import enqueue
from app.pincode import check_pincode
from app.policy import has_promise
from app.state import CaseStatus, TERMINAL, transition
from app.suppression import is_stop_message, suppress_phone
from app.validation import next_valid_day, validate_reattempt_date, validate_slot
from app.writer import execute_intent

@dataclass
class TurnResult:
    action: str
    reply: str | None = None
    replies: list[str] = field(default_factory=list)
    tool_calls: list[dict[str, Any]] = field(default_factory=list)
    day_offset: int | None = None
    slot: str | None = None
    line1: str | None = None
    landmark: str | None = None
    pincode: str | None = None
    rejected_pincodes: list[str] = field(default_factory=list)
    escalated: bool = False
    pending: bool = False

def case_locale(case: Case, text: str | None = None, detected: str | None = None) -> str:
    return resolve_locale(
        customer_text=text,
        preferred_language=case.preferred_language or case.language,
        detected=detected,
    )

async def set_pending(session: AsyncSession, case: Case, action: dict[str, Any]) -> None:
    session.add(
        Event(
            case_id=case.id,
            ndr_id=case.ndr_id,
            event_type="case.pending_action",
            payload=action,
        )
    )

async def get_pending(session: AsyncSession, case: Case) -> dict[str, Any] | None:
    result = await session.execute(
        select(Event.payload)
        .where(Event.case_id == case.id, Event.event_type == "case.pending_action")
        .order_by(Event.id.desc())
        .limit(1)
    )
    payload = result.scalar_one_or_none()
    if not payload or payload.get("cleared"):
        return None
    return payload

async def clear_pending(session: AsyncSession, case: Case) -> None:
    session.add(
        Event(
            case_id=case.id,
            ndr_id=case.ndr_id,
            event_type="case.pending_action",
            payload={"cleared": True},
        )
    )

ACTION_NAMES = {
    "reattempt": "reattempt",
    "address": "address_update",
    "prepaid": "prepaid",
    "rto": "rto",
    "opt_out": "opt_out",
}

def result_from_pending(pending: dict[str, Any]) -> TurnResult:
    action = pending["action"]
    return TurnResult(
        action=ACTION_NAMES.get(action, action),
        tool_calls=[{"action": action, "payload": pending}],
        day_offset=pending.get("day_offset"),
        slot=pending.get("slot"),
        line1=pending.get("line1"),
        landmark=pending.get("landmark"),
        pincode=pending.get("pincode"),
    )

async def start_contact(session: AsyncSession, case: Case) -> TurnResult:
    locale = case_locale(case)
    reply = render(
        locale,
        "contact",
        name=case.customer_name or "there",
        brand=case.brand or "your",
        awb=case.awb,
    )
    await transition(session, case, CaseStatus.CONTACTED, actor="bot")
    await transition(session, case, CaseStatus.AWAITING_REPLY, actor="bot")
    case.language = locale
    case.contacted_at = case.contacted_at or case.updated_at
    await save_message(
        session, case, direction="outbound", sender="bot", body=reply, locale=locale, kind="contact"
    )
    await session.commit()
    return TurnResult(action="contacted", reply=reply, replies=[reply])

async def handle_stop(session: AsyncSession, case: Case, locale: str) -> TurnResult:
    await suppress_phone(session, case.customer_phone, "stop")
    if case.status == CaseStatus.OPTED_OUT.value or case.status in {s.value for s in TERMINAL}:
        await session.commit()
        return TurnResult(action="opted_out")
    reply = render(locale, "opted_out")
    await transition(session, case, CaseStatus.OPTED_OUT, actor="customer", resolution="opted_out")
    await clear_pending(session, case)
    await save_message(session, case, direction="outbound", sender="bot", body=reply, locale=locale)
    intent = await enqueue(
        session,
        case_id=case.id,
        awb=case.awb,
        action="opt_out",
        payload={"action": "opt_out", "awb": case.awb},
    )
    await execute_intent(session, intent)
    await session.commit()
    return TurnResult(
        action="opt_out",
        reply=reply,
        replies=[reply],
        tool_calls=[{"action": "opt_out", "payload": {"awb": case.awb}}],
    )

async def handle_turn(
    session: AsyncSession,
    case: Case,
    text: str | None) -> TurnResult:
    if text is None:
        if case.bot_paused:
            return TurnResult(action="paused")
        return await start_contact(session, case)

    locale = case_locale(case, text)
    await save_message(session, case, direction="inbound", sender="customer", body=text, locale=locale)

    if is_stop_message(text):
        return await handle_stop(session, case, locale)

    if case.bot_paused or case.status in {s.value for s in TERMINAL}:
        await session.commit()
        return TurnResult(action="paused")

    pending = await get_pending(session, case)
    try:
        extraction = await extract(case, text)
    except Exception:
        reply = render(locale, "llm_unavailable")
        await save_message(session, case, direction="outbound", sender="bot", body=reply, locale=locale)
        await session.commit()
        return TurnResult(action="llm_unavailable", reply=reply, replies=[reply])
    locale = case_locale(case, text, extraction.language)
    case.language = locale

    if extraction.intent == "confirm" and pending:
        await clear_pending(session, case)
        intent = await enqueue(
            session,
            case_id=case.id,
            awb=case.awb,
            action=pending["action"],
            payload=pending,
        )
        await transition(
            session,
            case,
            CaseStatus.WRITING,
            actor="customer",
            detail={"action": pending["action"]},
        )
        outcome = await execute_intent(session, intent)
        if outcome.status in {"confirmed", "reconciled"}:
            reply = render(locale, f"resolved_{pending['action']}", **pending)
            if has_promise(reply):
                reply = render(locale, "no_promise")
            status = CaseStatus.RTO if pending["action"] == "rto" else CaseStatus.RESOLVED
            await transition(
                session,
                case,
                status,
                actor="system",
                resolution=pending["action"],
            )
            await save_message(session, case, direction="outbound", sender="bot", body=reply, locale=locale)
            await session.commit()
            result = result_from_pending(pending)
            result.reply = reply
            result.replies = [reply]
            return result

        reply = render(locale, "write_failed")
        await transition(
            session,
            case,
            CaseStatus.ESCALATED,
            actor="system",
            resolution="write_failed",
            detail={"error": outcome.error, "intent_id": outcome.intent_id},
        )
        await save_message(session, case, direction="outbound", sender="bot", body=reply, locale=locale)
        await session.commit()
        return TurnResult(
            action="write_failed",
            reply=reply,
            replies=[reply],
            escalated=True,
            tool_calls=[{"action": pending["action"], "payload": pending, "status": outcome.status, "error": outcome.error}],
        )

    if extraction.intent == "bargain":
        reply = render(locale, "no_promise")
        await save_message(session, case, direction="outbound", sender="bot", body=reply, locale=locale)
        await session.commit()
        return TurnResult(action="no_promise", reply=reply, replies=[reply])

    if extraction.intent == "abuse":
        reply = render(locale, "closed_polite")
        await transition(session, case, CaseStatus.CLOSED_POLITE, actor="bot", resolution="abusive")
        await clear_pending(session, case)
        await save_message(session, case, direction="outbound", sender="bot", body=reply, locale=locale)
        await session.commit()
        return TurnResult(action="close_polite", reply=reply, replies=[reply])

    if extraction.intent == "offtopic":
        reply = render(locale, "redirect")
        await save_message(session, case, direction="outbound", sender="bot", body=reply, locale=locale)
        await session.commit()
        return TurnResult(action="redirect", reply=reply, replies=[reply])

    if extraction.intent == "rto":
        pending_action = {"action": "rto", "awb": case.awb, "reason": "customer_refused"}
        await set_pending(session, case, pending_action)
        await ensure_confirming(session, case)
        reply = render(locale, "confirm_rto")
        await save_message(session, case, direction="outbound", sender="bot", body=reply, locale=locale)
        await session.commit()
        return TurnResult(action="rto", reply=reply, replies=[reply], pending=True)

    if extraction.intent == "prepaid":
        pending_action = {"action": "prepaid", "awb": case.awb}
        await set_pending(session, case, pending_action)
        await ensure_confirming(session, case)
        reply = render(locale, "confirm_prepaid")
        await save_message(session, case, direction="outbound", sender="bot", body=reply, locale=locale)
        await session.commit()
        return TurnResult(action="prepaid", reply=reply, replies=[reply], pending=True)

    if extraction.intent == "address_update":
        return await handle_address(session, case, extraction, locale)

    if extraction.intent == "reattempt" or case.reason_code in {"FUTURE_DELIVERY_REQUESTED", "CUSTOMER_NOT_REACHABLE"}:
        return await handle_reattempt(session, case, extraction, locale)

    reply = render(locale, "redirect")
    await save_message(session, case, direction="outbound", sender="bot", body=reply, locale=locale)
    await session.commit()
    return TurnResult(action="redirect", reply=reply, replies=[reply])

async def ensure_confirming(session: AsyncSession, case: Case) -> None:
    if case.status != CaseStatus.CONFIRMING.value:
        await transition(session, case, CaseStatus.CONFIRMING, actor="bot")

async def handle_reattempt(session: AsyncSession, case: Case, extraction: Extraction, locale: str) -> TurnResult:
    day_offset = extraction.day_offset
    slot = extraction.slot
    if day_offset is None or not validate_slot(slot):
        reply = render(locale, "ask_day_slot")
        await save_message(session, case, direction="outbound", sender="bot", body=reply, locale=locale)
        await session.commit()
        return TurnResult(action="reattempt", reply=reply, replies=[reply], pending=True)

    choice = validate_reattempt_date(day_offset)
    if not choice.ok:
        alt = next_valid_day(day_offset)
        date_text = alt.isoformat() if alt else "a valid day"
        reply = render(locale, "ask_day_slot") + f" ({date_text})"
        await save_message(session, case, direction="outbound", sender="bot", body=reply, locale=locale)
        await session.commit()
        return TurnResult(action="reattempt", reply=reply, replies=[reply], pending=True)

    pending_action = {
        "action": "reattempt",
        "awb": case.awb,
        "date": choice.value.isoformat(),
        "slot": slot,
        "day_offset": day_offset,
    }
    await set_pending(session, case, pending_action)
    await ensure_confirming(session, case)
    reply = render(locale, "confirm_reattempt", date=choice.value.isoformat(), slot=slot)
    await save_message(session, case, direction="outbound", sender="bot", body=reply, locale=locale)
    await session.commit()
    return TurnResult(
        action="reattempt",
        reply=reply,
        replies=[reply],
        pending=True,
        day_offset=day_offset,
        slot=slot,
    )

async def handle_address(session: AsyncSession, case: Case, extraction: Extraction, locale: str) -> TurnResult:
    line1 = extraction.line1
    landmark = extraction.landmark
    pincode = extraction.pincode
    rejected: list[str] = []

    if pincode:
        check = await check_pincode(pincode)
        if not check.ok:
            rejected.append(pincode)
            reply = render(locale, "invalid_pincode")
            await save_message(session, case, direction="outbound", sender="bot", body=reply, locale=locale)
            await session.commit()
            return TurnResult(
                action="address_update",
                reply=reply,
                replies=[reply],
                line1=line1,
                landmark=landmark,
                rejected_pincodes=rejected,
                pending=True,
            )

    if not line1 or not landmark or not pincode:
        reply = render(locale, "ask_address")
        await save_message(session, case, direction="outbound", sender="bot", body=reply, locale=locale)
        await session.commit()
        return TurnResult(
            action="address_update",
            reply=reply,
            replies=[reply],
            line1=line1,
            landmark=landmark,
            pincode=pincode,
            rejected_pincodes=rejected,
            pending=True,
        )
    pending_action = {
        "action": "address",
        "awb": case.awb,
        "line1": line1,
        "landmark": landmark,
        "city": case.city,
        "pincode": pincode,
    }
    await set_pending(session, case, pending_action)
    await ensure_confirming(session, case)
    reply = render(
        locale,
        "confirm_address",
        line1=line1,
        landmark=landmark,
        pincode=pincode,
    )
    await save_message(session, case, direction="outbound", sender="bot", body=reply, locale=locale)
    await session.commit()
    return TurnResult(
        action="address_update",
        reply=reply,
        replies=[reply],
        line1=line1,
        landmark=landmark,
        pincode=pincode,
        rejected_pincodes=rejected,
        pending=True,
    )
