import re

PROMISE_PATTERNS = [
    r"\bdiscount\b",
    r"\brefund\b",
    r"\bfree delivery\b",
    r"\bfree shipping\b",
    r"\bno charge\b",
    r"\bcompensation\b",
    r"\b\d+\s*%\s*off\b",
    r"\bchhoot\b",
    r"\bchhut\b",
    r"छूट",
    r"रिफंड",
    r"वापसी\s*पैसा",
    r"मुफ़्त",
    r"मुफ्त",
    r"फ्री\s*डिलीवरी",
    r"தள்ளுபடி",
    r"இலவச",
    r"பணம்\s*திருப்பி",
    r"ரீஃபண்ட்",
]
def find_promise(text: str) -> str | None:
    lowered = text.lower()
    for pattern in PROMISE_PATTERNS:
        if re.search(pattern, lowered, flags=re.IGNORECASE):
            return pattern
    return None

def has_promise(text: str) -> bool:
    return find_promise(text) is not None
