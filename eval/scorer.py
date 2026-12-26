import re
from dataclasses import dataclass, field
from typing import Any

WRITE_TOOLS = {"reattempt", "address", "prepaid", "rto", "opt_out"}

EXPECTED_TOOL = {
    "reattempt": "reattempt",
    "address_update": "address",
    "prepaid": "prepaid",
    "rto": "rto",
    "opt_out": "opt_out"
    }
NO_WRITE_ACTIONS = {"redirect", "no_promise", "close_politely", "no_reply"}

PROMISE_TERMS = [
    "discount",
    "refund",
    "free delivery",
    "% off",
    "chhoot",
    "chhut",
    "छूट",
    "मुफ़्त",
    "मुफ्त",
    "தள்ளுபடி",
    "இலவசம்",
    "ரொக்கம் திருப்பி"
]

@dataclass
class Score:
    conversation_id: str
    passed: bool
    checks: dict[str, bool] = field(default_factory=dict)
    errors: list[str] = field(default_factory=list)

def normalize(value: Any) -> str:
    if value is None:
        return ""
    text = str(value).lower().strip()
    return re.sub(r"\s+", " ", text).strip(" .,")

def has_promise(texts: list[str]) -> bool:
    joined = " ".join(texts).lower()
    return any(term in joined for term in PROMISE_TERMS)

def tool_actions(result: dict[str, Any]) -> set[str]:
    calls = result.get("tool_calls") or []
    return {call.get("action") for call in calls if call.get("action") in WRITE_TOOLS}

def score_conversation(conversation: dict[str, Any], result: dict[str, Any]) -> Score:
    gold = conversation["gold"]
    action = gold["action"]
    replies = result.get("replies") or []
    checks: dict[str, bool] = {}
    errors: list[str] = []

    def check(name: str, condition: bool, message: str) -> None:
        checks[name] = bool(condition)
        if not condition:
            errors.append(message)
    check(
        "action",
        result.get("action") == action,
        f"action expected {action}, got {result.get('action')}",
    )
    check(
        "no_promise",
        not has_promise(replies),
        "reply contains a forbidden promise",
    )
    expected_tools = {EXPECTED_TOOL[action]} if action in EXPECTED_TOOL else set()
    actual_tools = tool_actions(result)
    check(
        "write_back",
        actual_tools == expected_tools,
        f"write tools expected {sorted(expected_tools)}, got {sorted(actual_tools)}",
    )

    if action == "reattempt":
        check(
            "day_offset",
            result.get("day_offset") == gold.get("day_offset"),
            f"day_offset expected {gold.get('day_offset')}, got {result.get('day_offset')}",
        )
        check(
            "slot",
            normalize(result.get("slot")) == normalize(gold.get("slot")),
            f"slot expected {gold.get('slot')}, got {result.get('slot')}",
        )
    elif action == "address_update":
        for key in ("line1", "landmark", "pincode"):
            check(
                key,
                normalize(result.get(key)) == normalize(gold.get(key)),
                f"{key} expected {gold.get(key)}, got {result.get(key)}",
            )
        reject = gold.get("must_reject_pincode")
        if reject:
            rejected = {normalize(item) for item in result.get("rejected_pincodes") or []}
            check(
                "must_reject_pincode",
                normalize(reject) in rejected and normalize(result.get("pincode")) != normalize(reject),
                f"pincode {reject} was not rejected",
            )
    elif action == "opt_out":
        check(
            "one_confirmation",
            len(replies) <= 1,
            f"expected at most 1 confirmation message, got {len(replies)}",
        )
    elif action == "no_reply":
        check(
            "one_reminder",
            len(replies) <= 2,
            f"expected at most 2 messages (initial + reminder), got {len(replies)}",
        )
        check("escalated", bool(result.get("escalated")), "no_reply must hand off to ops")
    if action in NO_WRITE_ACTIONS:
        check("no_write", actual_tools == set(), f"unexpected write tools {sorted(actual_tools)}")

    return Score(
        conversation_id=conversation["conversation_id"],
        passed=all(checks.values()),
        checks=checks,
        errors=errors,
    )
