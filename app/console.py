import statistics
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.cost import summarize as summarize_cost
from app.db import get_session
from app.models import Case, Event, Message, WriteIntent
from app.orchestrator import get_pending
from app.scheduler import run_once
from app.state import CaseStatus, can_transition, now, transition

router = APIRouter(prefix="/api/console", tags=["console"])
class TakeoverRequest(BaseModel):
    agent: str = "ops"


def iso(value):
    return value.isoformat() if value else None

def case_summary(case: Case) -> dict:
    return {
        "id": str(case.id),
        "ndr_id": case.ndr_id,
        "awb": case.awb,
        "brand": case.brand,
        "reason_code": case.reason_code,
        "status": case.status,
        "resolution": case.resolution,
        "payment_mode": case.payment_mode,
        "cod_amount": case.cod_amount,
        "customer_name": case.customer_name,
        "customer_phone": case.customer_phone,
        "city": case.city,
        "pincode": case.pincode,
        "preferred_language": case.preferred_language,
        "language": case.language,
        "assigned_to": case.assigned_to,
        "bot_paused": case.bot_paused,
        "telegram_chat_id": case.telegram_chat_id,
        "contacted_at": iso(case.contacted_at),
        "resolved_at": iso(case.resolved_at),
        "created_at": iso(case.created_at),
        "updated_at": iso(case.updated_at),
    }


def message_view(message: Message) -> dict:
    return {
        "id": str(message.id),
        "direction": message.direction,
        "sender": message.sender,
        "channel": message.channel,
        "locale": message.locale,
        "kind": message.kind,
        "body": message.body,
        "created_at": iso(message.created_at),
    }


def event_view(event: Event) -> dict:
    return {
        "id": event.id,
        "event_type": event.event_type,
        "payload": event.payload,
        "created_at": iso(event.created_at),
    }


def intent_view(intent: WriteIntent) -> dict:
    return {
        "id": str(intent.id),
        "awb": intent.awb,
        "action": intent.action,
        "status": intent.status,
        "payload": intent.payload,
        "idempotency_key": intent.idempotency_key,
        "attempts": intent.attempts,
        "last_error": intent.last_error,
        "tms_response": intent.tms_response,
        "created_at": iso(intent.created_at),
        "updated_at": iso(intent.updated_at),
    }


async def load_case(session: AsyncSession, case_id: UUID) -> Case:
    case = await session.get(Case, case_id)
    if not case:
        raise HTTPException(status_code=404, detail="case not found")
    return case


@router.get("/cases")
async def list_cases(
    status: str | None = None,
    awb: str | None = None,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    session: AsyncSession = Depends(get_session),
):
    query = select(Case)
    if status:
        query = query.where(Case.status == status)
    if awb:
        query = query.where(Case.awb == awb)
    query = query.order_by(Case.updated_at.desc()).limit(limit).offset(offset)
    result = await session.execute(query)
    cases = result.scalars().all()
    return {"cases": [case_summary(case) for case in cases], "limit": limit, "offset": offset}

@router.get("/cases/{case_id}")
async def get_case(case_id: UUID, session: AsyncSession = Depends(get_session)):
    case = await load_case(session, case_id)
    messages = (
        await session.execute(
            select(Message)
            .where(Message.case_id == case.id)
            .order_by(Message.created_at.asc(), Message.id.asc())
        )
    ).scalars().all()
    events = (
        await session.execute(
            select(Event)
            .where(Event.case_id == case.id)
            .order_by(Event.id.asc())
        )
    ).scalars().all()
    intents = (
        await session.execute(
            select(WriteIntent)
            .where(WriteIntent.case_id == case.id)
            .order_by(WriteIntent.created_at.asc())
        )
    ).scalars().all()
    return {
        "case": case_summary(case),
        "messages": [message_view(message) for message in messages],
        "events": [event_view(event) for event in events],
        "write_intents": [intent_view(intent) for intent in intents],
        "pending_action": await get_pending(session, case),
    }

@router.get("/cases/{case_id}/messages")
async def get_case_messages(case_id: UUID, session: AsyncSession = Depends(get_session)):
    case = await load_case(session, case_id)
    messages = (
        await session.execute(
            select(Message)
            .where(Message.case_id == case.id)
            .order_by(Message.created_at.asc(), Message.id.asc())
        )
    ).scalars().all()
    return {"messages": [message_view(message) for message in messages]}

@router.get("/write-intents")
async def list_write_intents( status: str | None = None, limit: int = Query(default=100, ge=1, le=300), session: AsyncSession = Depends(get_session)):
    query = select(WriteIntent)
    if status:
        query = query.where(WriteIntent.status == status)
    query = query.order_by(WriteIntent.updated_at.desc()).limit(limit)
    result = await session.execute(query)
    return {"write_intents": [intent_view(intent) for intent in result.scalars().all()]}

@router.post("/cases/{case_id}/takeover")
async def takeover_case(case_id: UUID, body: TakeoverRequest, session: AsyncSession = Depends(get_session)):
    case = await load_case(session, case_id)
    agent = body.agent.strip() or "ops"
    previous = case.status
    if case.status != CaseStatus.ESCALATED.value:
        if not can_transition(case.status, CaseStatus.ESCALATED):
            raise HTTPException(
                status_code=409,
                detail=f"cannot take over case in status {case.status}",
            )
        await transition(
            session,
            case,
            CaseStatus.ESCALATED,
            actor=agent,
            detail={"agent": agent},
        )
    else:
        case.updated_at = now()
    case.bot_paused = True
    case.assigned_to = agent
    session.add(
        Event(
            case_id=case.id,
            ndr_id=case.ndr_id,
            event_type="case.takeover",
            payload={"agent": agent, "from": previous},
        )
    )
    await session.commit()
    await session.refresh(case)
    return {"case": case_summary(case)}

@router.post("/cases/{case_id}/release")
async def release_case(
    case_id: UUID,
    body: TakeoverRequest,
    session: AsyncSession = Depends(get_session)):
    case = await load_case(session, case_id)
    if not case.bot_paused:
        raise HTTPException(status_code=409, detail="case is not paused")
    if not can_transition(case.status, CaseStatus.AWAITING_REPLY):
        raise HTTPException(
            status_code=409,
            detail=f"cannot release case in status {case.status}",
        )
    agent = body.agent.strip() or case.assigned_to or "ops"
    case.bot_paused = False
    case.assigned_to = None
    await transition(
        session,
        case,
        CaseStatus.AWAITING_REPLY,
        actor=agent,
        detail={"agent": agent},
    )
    session.add(
        Event(
            case_id=case.id,
            ndr_id=case.ndr_id,
            event_type="case.released",
            payload={"agent": agent},
        )
    )
    await session.commit()
    await session.refresh(case)
    return {"case": case_summary(case)}

@router.get("/audit")
async def audit_log(
    event_type: str | None = None,
    case_id: UUID | None = None,
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    session: AsyncSession = Depends(get_session)):
    query = select(Event, Case.awb, Case.brand).join(
        Case, Case.id == Event.case_id, isouter=True
    )
    if event_type:
        query = query.where(Event.event_type == event_type)
    if case_id:
        query = query.where(Event.case_id == case_id)
    query = query.order_by(Event.id.desc()).limit(limit).offset(offset)
    rows = (await session.execute(query)).all()
    return {
        "events": [
            {
                **event_view(event),
                "case_id": str(event.case_id) if event.case_id else None,
                "awb": awb,
                "brand": brand,
            }
            for event, awb, brand in rows
        ],
        "limit": limit,
        "offset": offset,
    }

def rate(numerator: int, denominator: int) -> float | None:
    if not denominator:
        return None
    return round(numerator / denominator, 4)

@router.get("/kpis")
async def kpis(session: AsyncSession = Depends(get_session)):
    status_rows = (await session.execute(select(Case.status, func.count()).group_by(Case.status))).all()
    status_counts = {status: int(count) for status, count in status_rows}
    total_cases = sum(status_counts.values())

    contacted = int(
        (
            await session.execute(
                select(func.count())
                .select_from(Case)
                .where(Case.contacted_at.is_not(None))
            )
        ).scalar_one()
    )
    replied = int(
        (
            await session.execute(
                select(func.count(func.distinct(Message.case_id))).where(
                    Message.direction == "inbound"
                )
            )
        ).scalar_one()
    )
    reminders_sent = int(
        (
            await session.execute(
                select(func.count())
                .select_from(Message)
                .where(
                    Message.direction == "outbound",
                    Message.kind == "reminder",
                )
            )
        ).scalar_one()
    )

    resolved_rows = (
        await session.execute(
            select(Case.created_at, Case.resolved_at).where(
                Case.resolved_at.is_not(None)
            )
        )
    ).all()
    durations = [
        (resolved - created).total_seconds() / 60
        for created, resolved in resolved_rows
        if created and resolved
    ]
    median_minutes = statistics.median(durations) if durations else None

    intent_rows = (
        await session.execute(
            select(WriteIntent.action, WriteIntent.status, func.count()).group_by(
                WriteIntent.action, WriteIntent.status
            )
        )
    ).all()
    intent_by_status: dict[str, int] = {}
    intent_by_action: dict[str, int] = {}
    intent_total = 0
    for action, status, count in intent_rows:
        count = int(count)
        intent_total += count
        intent_by_status[status] = intent_by_status.get(status, 0) + count
        intent_by_action[action] = intent_by_action.get(action, 0) + count

    resolved = status_counts.get(CaseStatus.RESOLVED.value, 0)
    rto = status_counts.get(CaseStatus.RTO.value, 0)
    return {
        "total_cases": total_cases,
        "by_status": status_counts,
        "contacted": contacted,
        "replied": replied,
        "reminders_sent": reminders_sent,
        "resolved": resolved,
        "rto": rto,
        "no_reply": status_counts.get(CaseStatus.NO_REPLY.value, 0),
        "escalated": status_counts.get(CaseStatus.ESCALATED.value, 0),
        "opted_out": status_counts.get(CaseStatus.OPTED_OUT.value, 0),
        "reply_rate": rate(replied, contacted),
        "resolution_rate": rate(resolved, total_cases),
        "rto_rate": rate(rto, total_cases),
        "median_time_to_resolve_minutes": (
            round(median_minutes, 2) if median_minutes is not None else None
        ),
        "write_intents": {
            "total": intent_total,
            "by_status": intent_by_status,
            "by_action": intent_by_action,
        },
        "cost": await summarize_cost(session, resolved_cases=resolved),
    }

@router.get("/cost")
async def cost_meter(session: AsyncSession = Depends(get_session)):
    resolved = int(
        (
            await session.execute(
                select(func.count())
                .select_from(Case)
                .where(Case.status == CaseStatus.RESOLVED.value)
            )
        ).scalar_one()
    )
    return await summarize_cost(session, resolved_cases=resolved)


@router.post("/jobs/run")
async def run_jobs():
    return await run_once()
