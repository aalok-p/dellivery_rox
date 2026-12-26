from datetime import datetime
from typing import Any
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession
from app.models import Case, Event

def parse_time(value: str | None) -> datetime | None:
    if not value:
        return None
    return datetime.fromisoformat(value.replace("Z", "+00:00"))

async def ingest_ndr(session: AsyncSession, ndr: dict[str, Any]) -> bool:
    customer = ndr.get("customer") or {}
    address = ndr.get("address") or {}

    values = {
        "ndr_id": ndr["ndr_id"],
        "awb": ndr["awb"],
        "brand": ndr.get("brand"),
        "reason_code": ndr["reason_code"],
        "courier_remark": ndr.get("courier_remark"),
        "attempt_no": ndr.get("attempt_no"),
        "attempted_at": parse_time(ndr.get("attempted_at")),
        "payment_mode": ndr.get("payment_mode"),
        "cod_amount": ndr.get("cod_amount"),
        "customer_name": customer.get("name"),
        "customer_phone": customer.get("phone"),
        "preferred_language": customer.get("preferred_language"),
        "address_line1": address.get("line1"),
        "city": address.get("city"),
        "pincode": address.get("pincode"),
        "items": ndr.get("items") or [],
    }
    stmt = (
        pg_insert(Case)
        .values(**values)
        .on_conflict_do_nothing(index_elements=["ndr_id"])
        .returning(Case.id)
    )
    result = await session.execute(stmt)
    case_id = result.scalar_one_or_none()
    if case_id is None:
        return False

    session.add(
        Event(
            case_id=case_id,
            ndr_id=ndr["ndr_id"],
            event_type="ndr.ingested",
            payload={
                "reason_code": ndr["reason_code"],
                "attempt_no": ndr.get("attempt_no"),
                "brand": ndr.get("brand"),
            },
        )
    )
    await session.commit()
    return True
