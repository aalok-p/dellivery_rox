import re
from datetime import datetime
from typing import Any, Literal
from zoneinfo import ZoneInfo
from pydantic import BaseModel, ConfigDict
from app.llm import get_llm_client
from app.models import Case
from app.privacy import redact_text

Intent = Literal[
    "reattempt",
    "address_update",
    "prepaid",
    "rto",
    "bargain",
    "abuse",
    "offtopic",
    "stop",
    "confirm",
    "other",
]
Slot = Literal["morning", "afternoon", "evening"]
Language = Literal["en", "hi", "hinglish", "ta"]

PINCODE_CANDIDATE = re.compile(r"(?<!\d)\d{5,6}(?!\d)")
DEVANAGARI = re.compile(r"[\u0900-\u097F]")
TAMIL = re.compile(r"[\u0B80-\u0BFF]")

PREPAMBLES = [
    r"^.*?address is wrong\.?\s*(?:it is\s*)?",
    r"^.*?address galat hai\.?\s*",
    r"^.*?house no is missing\.?\s*(?:full address:\s*)?",
    r"^.*?ghar ka number missing tha\.?\s*",
    r"^.*?முகவரி தவறு\.?\s*",
    r"^.*?पता गलत है[।.]?\s*",
    r"^.*?full address:\s*",
]
LANDMARK_PATTERNS = [
    r"landmark\s*[:\-]?\s*([^,]+)",
    r"near\s+([^,]+)",
    r"([^,]+?)\s+ke\s+paas",
    r"([^,]+?)\s+के\s+पास",
    r"([^,]+?)\s+அருகில்",
]
DAY_PATTERNS: list[tuple[int, list[str]]] = [
    (
        2,
        [
            r"day after tomorrow",
            r"\bparso\b",
            r"\bparson\b",
            r"परसों",
            r"நாளை\s*மறுநாள்",
        ],
    ),
    (
        1,
        [
            r"\btomorrow\b",
            r"\bkal\b",
            r"कल",
            r"நாளை",
        ],
    ),
    (
        0,
        [
            r"\btoday\b",
            r"\baaj\b",
            r"आज",
            r"இன்று",
        ],
    ),
]
SLOT_PATTERNS: dict[str, list[str]] = {
    "morning": [r"\bmorning\b", r"\bsubah\b", r"\bsavera\b", r"सुबह", r"காலை"],
    "afternoon": [r"\bafternoon\b", r"\bdopahar\b", r"\bdopehar\b", r"दोपहर", r"மதியம்"],
    "evening": [r"\bevening\b", r"\bshaam\b", r"\bsham\b", r"शाम", r"மாலை"],
}

class LlmExtraction(BaseModel):
    model_config = ConfigDict(extra="forbid")

    intent: Intent
    day_offset: int | None
    slot: Slot | None
    language: Language | None
class Extraction(BaseModel):
    intent: Intent
    day_offset: int | None = None
    slot: Slot | None = None
    language: Language | None = None
    line1: str | None = None
    landmark: str | None = None
    pincode: str | None = None
    address_given: bool = False
    model: str | None = None
    tokens_in: int = 0
    tokens_out: int = 0

def find_pincodes(text: str) -> list[str]:
    return PINCODE_CANDIDATE.findall(text)

def find_landmark(text: str) -> str | None:
    for pattern in LANDMARK_PATTERNS:
        match = re.search(pattern, text, flags=re.IGNORECASE)
        if match:
            landmark = match.group(1).strip(" .,")
            if landmark and not re.fullmatch(r"\d{5,6}", landmark):
                return landmark
    return None

def strip_preambles(text: str) -> str:
    cleaned = text
    for pattern in PREPAMBLES:
        cleaned = re.sub(pattern, "", cleaned, flags=re.IGNORECASE | re.DOTALL)
    return cleaned

ADDRESS_CUES = [
    r"\baddress\b",
    r"\bpincode\b",
    r"\bpin code\b",
    r"\bhouse\b",
    r"\bflat\b",
    r"\bplot\b",
    r"\bdoor\b",
    r"\bfloor\b",
    r"\bblock\b",
    r"\bsector\b",
    r"\broad\b",
    r"\bstreet\b",
    r"\blane\b",
    r"\bghar\b",
    r"\bmakaan\b",
    r"\bmakan\b",
    r"पता",
    r"मकान",
    r"घर",
    r"पिन",
    r"गली",
    r"முகவரி",
    r"வீடு",
    r"பின்",
]
def has_address_cue(text: str) -> bool:
    lowered = text.lower()
    return any(re.search(pattern, lowered, flags=re.IGNORECASE) for pattern in ADDRESS_CUES)

def find_line1(text: str, landmark: str | None) -> str | None:
    body = strip_preambles(text)
    clauses = [clause.strip(" .,") for clause in body.split(",")]
    kept = []
    for clause in clauses:
        lower = clause.lower()
        if not clause:
            continue
        if PINCODE_CANDIDATE.search(clause):
            continue
        if any(
            marker in lower
            for marker in ("landmark", "near ", "ke paas", "ke aas paas", "அருகில்", "के पास")
        ):
            continue
        if landmark and lower.strip() == landmark.lower():
            continue
        kept.append(clause)
    line1 = ", ".join(kept).strip(" .,")
    if not re.search(r"\d", line1):
        return None
    if len(line1) < 4:
        return None
    return line1

def parse_address(text: str) -> tuple[str | None, str | None, str | None, bool]:
    pincodes = find_pincodes(text)
    pincode = pincodes[-1] if pincodes else None
    landmark = find_landmark(text)
    line1 = find_line1(text, landmark)
    cue = has_address_cue(text)
    strong = bool(pincode) or (bool(line1) and bool(landmark)) or (cue and (bool(line1) or bool(landmark) or bool(pincode)))
    if not strong:
        line1 = None
        landmark = None
        pincode = None
    return line1, landmark, pincode, strong

def detect_day(text: str) -> int | None:
    for offset, patterns in DAY_PATTERNS:
        if any(re.search(pattern, text, flags=re.IGNORECASE) for pattern in patterns):
            return offset
    return None

def detect_slot(text: str) -> str | None:
    for slot, patterns in SLOT_PATTERNS.items():
        if any(re.search(pattern, text, flags=re.IGNORECASE) for pattern in patterns):
            return slot
    return None

def detect_language(text: str) -> Language | None:
    if DEVANAGARI.search(text):
        return "hi"
    if TAMIL.search(text):
        return "ta"
    return None

def mask_address(text: str,line1: str | None,landmark: str | None, pincodes: list[str]) -> str:
    masked = text
    for pincode in sorted(set(pincodes), key=len, reverse=True):
        masked = re.sub(rf"(?<!\d){re.escape(pincode)}(?!\d)", "[PINCODE]", masked)
    if line1:
        masked = re.sub(re.escape(line1), "[ADDRESS]", masked, flags=re.IGNORECASE)
    if landmark:
        masked = re.sub(re.escape(landmark), "[LANDMARK]", masked, flags=re.IGNORECASE)
    return masked

def system_prompt() -> str:
    today = datetime.now(ZoneInfo("Asia/Kolkata")).date().isoformat()
    return (
        "You classify a customer reply about a failed delivery (NDR) for an Indian "
        "logistics desk. Return JSON only. Text may contain placeholders like "
        "[ADDRESS], [LANDMARK], [PINCODE], [PHONE], [NAME]; never invent them.\n"
        f"Today in IST is {today}.\n"
        "intent: reattempt (customer wants delivery or a new time), "
        "address_update (address is wrong or customer gives address details), "
        "prepaid (customer cannot pay cash or wants to pay online), "
        "rto (customer refuses, says not ordered, cancel or return), "
        "bargain (asks for discount, refund or free), abuse (insults or angry abuse), "
        "offtopic (unrelated question), stop (wants no more messages), "
        "confirm (agrees or confirms), other.\n"
        "day_offset: 0 today, 1 tomorrow, 2 day after tomorrow, 3 in three days. "
        "Use null if no day is mentioned.\n"
        "slot: morning, afternoon or evening. Use null if none.\n"
        "language: en, hi (Devanagari), hinglish (roman Hindi), ta (Tamil)."
    )

def schema_for(model: type[BaseModel]) -> dict[str, Any]:
    schema = model.model_json_schema()
    schema["required"] = list(schema["properties"].keys())
    return schema

async def extract(case: Case, text: str) -> Extraction:
    line1, landmark, pincode, strong_address = parse_address(text)
    pincodes = find_pincodes(text)
    masked = mask_address(text, line1, landmark, pincodes)
    safe_text = redact_text(masked, case)

    result = await get_llm_client().complete_json(
        system=system_prompt(),
        user=(
            f"reason_code: {case.reason_code}\n"
            f"city: {case.city}\n"
            f"message: {safe_text}"
        ),
        schema=schema_for(LlmExtraction),
        schema_name="extraction",
    )
    llm = LlmExtraction.model_validate(result.content)

    address_given = strong_address
    intent = llm.intent
    if address_given and llm.intent not in {"bargain", "stop", "confirm", "abuse", "rto", "offtopic"}:
        intent = "address_update"
    day_offset = detect_day(text)
    if day_offset is None:
        day_offset = llm.day_offset
    slot = detect_slot(text)
    if slot is None:
        slot = llm.slot
    language = detect_language(text) or llm.language

    return Extraction(
        intent=intent,
        day_offset=day_offset,
        slot=slot,
        language=language,
        line1=line1,
        landmark=landmark,
        pincode=pincode,
        address_given=address_given,
        model=result.model,
        tokens_in=result.tokens_in,
        tokens_out=result.tokens_out,
    )
