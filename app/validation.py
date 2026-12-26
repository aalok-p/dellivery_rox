from dataclasses import dataclass
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

SLOTS = {"morning", "afternoon", "evening"}
IST = ZoneInfo("Asia/Kolkata")

@dataclass
class DateChoice:
    ok: bool
    value: date | None = None
    reason: str | None = None

def today_ist() -> date:
    return datetime.now(IST).date()

def parse_day_offset(text: str | None) -> int | None:
    if not text:
        return None
    lowered = text.lower()
    if "day after tomorrow" in lowered or "parso" in lowered or "परसों" in lowered or "நாளை மறுநாள்" in lowered:
        return 2
    if "tomorrow" in lowered or "kal" in lowered or "कल" in lowered or "நாளை" in lowered:
        return 1
    if "today" in lowered or "aaj" in lowered or "आज" in lowered or "இன்று" in lowered:
        return 0
    return None

def validate_slot(slot: str | None) -> bool:
    return (slot or "").lower() in SLOTS

def validate_reattempt_date(day_offset: int, *, today: date | None = None) -> DateChoice:
    base = today or today_ist()
    if day_offset < 0 or day_offset > 3:
        return DateChoice(False, reason="day must be today or within 3 days")
    chosen = base + timedelta(days=day_offset)
    if chosen.weekday() == 6:
        return DateChoice(False, value=chosen, reason="sunday is not allowed")
    return DateChoice(True, value=chosen)

def next_valid_day(day_offset: int, *, today: date | None = None) -> date | None:
    base = today or today_ist()
    for offset in range(day_offset, 4):
        choice = validate_reattempt_date(offset, today=base)
        if choice.ok and choice.value:
            return choice.value
    for offset in range(day_offset - 1, -1, -1):
        choice = validate_reattempt_date(offset, today=base)
        if choice.ok and choice.value:
            return choice.value
    return None
