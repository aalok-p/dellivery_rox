from datetime import datetime, timedelta
from typing import Any
from sqlalchemy.ext.asyncio import AsyncSession
from app.ingest import ingest_ndr, parse_time
from app.tms import get_tms_client

OVERLAP = timedelta(minutes=10)
cursor: datetime | None = None

async def poll_once(session: AsyncSession) -> dict[str, Any]:
    global cursor
    tms = get_tms_client()
    page = 1
    scanned = 0
    ingested = 0
    newest = cursor

    while True:
        response = await tms.list_ndr(status="open", page=page, per_page=50)
        for ndr in response["data"]:
            scanned += 1
            attempted_at = parse_time(ndr.get("attempted_at"))
            if attempted_at and (newest is None or attempted_at > newest):
                newest = attempted_at
            fresh = (
                attempted_at is None
                or cursor is None
                or attempted_at > cursor - OVERLAP
            )
            if fresh and await ingest_ndr(session, ndr):
                ingested += 1
        next_page = response.get("next_page")
        if not next_page:
            break
        page = next_page

    cursor = newest
    return {
        "scanned": scanned,
        "ingested": ingested,
        "cursor": newest.isoformat() if newest else None,
    }
