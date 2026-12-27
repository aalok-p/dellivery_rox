from dataclasses import dataclass
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.config import get_settings
from app.models import Case, Event

USAGE_EVENT = "llm.usage"
BUDGET_PER_RESCUE_INR = 10.0

@dataclass
class UsageCost:
    tokens_in: int
    tokens_out: int
    cost_usd: float
    cost_inr: float

def compute_cost(tokens_in: int, tokens_out: int) -> UsageCost:
    settings = get_settings()
    usd = (
        tokens_in / 1_000_000 * settings.llm_input_usd_per_million
        + tokens_out / 1_000_000 * settings.llm_output_usd_per_million
    )
    return UsageCost(
        tokens_in=int(tokens_in or 0),
        tokens_out=int(tokens_out or 0),
        cost_usd=round(usd, 6),
        cost_inr=round(usd * settings.usd_to_inr, 6),
    )

async def record_usage(session: AsyncSession, case: Case, extraction) -> Event | None:
    if not extraction.model:
        return None
    cost = compute_cost(extraction.tokens_in, extraction.tokens_out)
    event = Event(
        case_id=case.id,
        ndr_id=case.ndr_id,
        event_type=USAGE_EVENT,
        payload={
            "model": extraction.model,
            "tokens_in": cost.tokens_in,
            "tokens_out": cost.tokens_out,
            "cost_usd": cost.cost_usd,
            "cost_inr": cost.cost_inr,
        },
    )
    session.add(event)
    return event

async def summarize(session: AsyncSession, *, resolved_cases: int) -> dict:
    result = await session.execute(select(Event).where(Event.event_type == USAGE_EVENT))
    events = list(result.scalars().all())
    calls = len(events)
    tokens_in = 0
    tokens_out = 0
    cost_usd = 0.0
    cost_inr = 0.0
    case_ids: set[str] = set()
    models: set[str] = set()
    for event in events:
        payload = event.payload or {}
        tokens_in += int(payload.get("tokens_in") or 0)
        tokens_out += int(payload.get("tokens_out") or 0)
        cost_usd += float(payload.get("cost_usd") or 0)
        cost_inr += float(payload.get("cost_inr") or 0)
        if event.case_id:
            case_ids.add(str(event.case_id))
        if payload.get("model"):
            models.add(str(payload["model"]))

    cost_inr_total = round(cost_inr, 4)
    per_rescue = (
        round(cost_inr_total / resolved_cases, 4) if resolved_cases else None
    )
    return {
        "calls": calls,
        "tokens_in": tokens_in,
        "tokens_out": tokens_out,
        "cost_usd": round(cost_usd, 6),
        "cost_inr": cost_inr_total,
        "metered_cases": len(case_ids),
        "avg_cost_per_case_inr": (
            round(cost_inr_total / len(case_ids), 4) if case_ids else None
        ),
        "resolved_cases": resolved_cases,
        "cost_per_rescued_case_inr": per_rescue,
        "budget_per_rescue_inr": BUDGET_PER_RESCUE_INR,
        "within_budget": (
            per_rescue <= BUDGET_PER_RESCUE_INR if per_rescue is not None else None
        ),
        "models": sorted(models),
    }
