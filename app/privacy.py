import hashlib
import re
from typing import Any

from app.config import get_settings
from app.models import Case

PHONE_PATTERN = re.compile(r"(?:\+?91[\-\s]?)?[6-9]\d{9}")
PINCODE_PATTERN = re.compile(r"\b[1-9]\d{5}\b")


def normalize_phone(phone: str | None) -> str:
    if not phone:
        return ""
    digits = re.sub(r"\D", "", phone)
    return digits[-10:]


def hash_phone(phone: str | None) -> str:
    digest = hashlib.sha256()
    digest.update(get_settings().pii_salt.encode())
    digest.update(normalize_phone(phone).encode())
    return digest.hexdigest()


def replace_known(text: str, value: str | None, placeholder: str) -> str:
    if not value or len(value.strip()) < 3:
        return text
    return re.sub(re.escape(value.strip()), placeholder, text, flags=re.IGNORECASE)


def redact_text(text: str, case: Case | None = None) -> str:
    redacted = text
    if case is not None:
        redacted = replace_known(redacted, case.customer_phone, "[PHONE]")
        redacted = replace_known(redacted, case.customer_name, "[NAME]")
        redacted = replace_known(redacted, case.address_line1, "[ADDRESS]")
        redacted = replace_known(redacted, case.pincode, "[PINCODE]")
    redacted = PHONE_PATTERN.sub("[PHONE]", redacted)
    redacted = PINCODE_PATTERN.sub("[PINCODE]", redacted)
    return redacted


def safe_case_context(case: Case) -> dict[str, Any]:
    return {
        "case_id": str(case.id),
        "brand": case.brand,
        "reason_code": case.reason_code,
        "courier_remark": case.courier_remark,
        "attempt_no": case.attempt_no,
        "payment_mode": case.payment_mode,
        "cod_amount": case.cod_amount,
        "city": case.city,
        "preferred_language": case.preferred_language,
        "language": case.language,
        "status": case.status,
        "items": [
            {"name": item.get("name"), "qty": item.get("qty")}
            for item in (case.items or [])
        ],
    }
