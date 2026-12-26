import re
from dataclasses import dataclass
from typing import Any
from app.tms import get_tms_client

PINCODE = re.compile(r"^[1-9]\d{5}$")

@dataclass
class PincodeCheck:
    ok: bool
    pincode: str
    serviceable: bool = False
    reason: str | None = None
    details: dict[str, Any] | None = None

async def check_pincode(pincode: str | None) -> PincodeCheck:
    value = (pincode or "").strip()
    if not PINCODE.fullmatch(value):
        return PincodeCheck(False, value, reason="invalid_pincode")

    details = await get_tms_client().get_pincode(value)
    if not details.get("valid", False):
        return PincodeCheck(False, value, reason="invalid_pincode", details=details)
    if not details.get("serviceable", False):
        return PincodeCheck(
            False,
            value,
            serviceable=False,
            reason="not_serviceable",
            details=details,
        )
    return PincodeCheck(True, value, serviceable=True, details=details)
