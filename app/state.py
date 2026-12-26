from datetime import datetime, timezone
from enum import StrEnum
from typing import Any
from sqlalchemy.ext.asyncio import AsyncSession
from app.models import Case, Event

class CaseStatus(StrEnum):
    NEW = "new"
    CONTACTED = "contacted"
    AWAITING_REPLY = "awaiting_reply"
    REMINDER_SENT = "reminder_sent"
    CONFIRMING = "confirming"
    WRITING = "writing"
    RESOLVED = "resolved"
    ESCALATED = "escalated"
    OPTED_OUT = "opted_out"
    RTO = "rto"
    CLOSED_POLITE = "closed_polite"
    NO_REPLY = "no_reply"

TERMINAL = {
    CaseStatus.RESOLVED,
    CaseStatus.OPTED_OUT,
    CaseStatus.RTO,
    CaseStatus.CLOSED_POLITE,
    CaseStatus.NO_REPLY,
}
ALLOWED: dict[CaseStatus, set[CaseStatus]] = {
    CaseStatus.NEW: {
        CaseStatus.CONTACTED,
        CaseStatus.OPTED_OUT,
        CaseStatus.ESCALATED,
    },
    CaseStatus.CONTACTED: {
        CaseStatus.AWAITING_REPLY,
        CaseStatus.CONFIRMING,
        CaseStatus.WRITING,
        CaseStatus.RESOLVED,
        CaseStatus.OPTED_OUT,
        CaseStatus.RTO,
        CaseStatus.CLOSED_POLITE,
        CaseStatus.ESCALATED,
    },
    CaseStatus.AWAITING_REPLY: {
        CaseStatus.REMINDER_SENT,
        CaseStatus.CONFIRMING,
        CaseStatus.WRITING,
        CaseStatus.RESOLVED,
        CaseStatus.OPTED_OUT,
        CaseStatus.RTO,
        CaseStatus.CLOSED_POLITE,
        CaseStatus.ESCALATED,
    },
    CaseStatus.REMINDER_SENT: {
        CaseStatus.CONFIRMING,
        CaseStatus.WRITING,
        CaseStatus.RESOLVED,
        CaseStatus.OPTED_OUT,
        CaseStatus.RTO,
        CaseStatus.CLOSED_POLITE,
        CaseStatus.NO_REPLY,
        CaseStatus.ESCALATED,
    },
    CaseStatus.CONFIRMING: {
        CaseStatus.WRITING,
        CaseStatus.AWAITING_REPLY,
        CaseStatus.OPTED_OUT,
        CaseStatus.RTO,
        CaseStatus.CLOSED_POLITE,
        CaseStatus.ESCALATED,
    },
    CaseStatus.WRITING: {
        CaseStatus.RESOLVED,
        CaseStatus.RTO,
        CaseStatus.OPTED_OUT,
        CaseStatus.ESCALATED,
    },
    CaseStatus.ESCALATED: {
        CaseStatus.AWAITING_REPLY,
        CaseStatus.CONFIRMING,
        CaseStatus.WRITING,
        CaseStatus.RESOLVED,
        CaseStatus.OPTED_OUT,
        CaseStatus.RTO,
        CaseStatus.CLOSED_POLITE,
    },
    **{status: set() for status in TERMINAL},
}
def now() -> datetime:
    return datetime.now(timezone.utc)

class InvalidTransition(ValueError):
    pass

def can_transition(current: CaseStatus | str, target: CaseStatus | str) -> bool:
    return CaseStatus(target) in ALLOWED[CaseStatus(current)]

async def transition(session: AsyncSession,case: Case, target: CaseStatus | str,*,actor: str = "system", detail: dict[str, Any] | None = None, **fields: Any) -> Case:
    current = case.status
    if not can_transition(current, target):
        raise InvalidTransition(f"{current} -> {target} is not allowed")

    case.status = str(target)
    case.updated_at = now()
    for key, value in fields.items():
        setattr(case, key, value)

    event_payload = {"from": current, "to": str(target), "actor": actor}
    if detail:
        event_payload.update(detail)
    session.add(
        Event(
            case_id=case.id,
            ndr_id=case.ndr_id,
            event_type="case.status_changed",
            payload=event_payload,
        )
    )
    return case
