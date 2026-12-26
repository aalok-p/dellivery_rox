import argparse
import asyncio
import inspect
import json
from collections import Counter
from pathlib import Path
from typing import Any, Awaitable, Callable
from eval.scorer import Score, score_conversation

Runner = Callable[[dict[str, Any]], dict[str, Any] | Awaitable[dict[str, Any]]]

def load_convo(path: str) -> list[dict[str, Any]]:
    with open(path, encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]

async def evaluate(conversations: list[dict[str, Any]], run: Runner) -> list[Score]:
    scores = []
    for conversation in conversations:
        result = run(conversation)
        if inspect.isawaitable(result):
            result = await result
        scores.append(score_conversation(conversation, result))
    return scores

def summarize(scores: list[Score]) -> dict[str, Any]:
    passed = sum(1 for score in scores if score.passed)
    check_totals: Counter[str] = Counter()
    check_failures: Counter[str] = Counter()
    for score in scores:
        for name, ok in score.checks.items():
            check_totals[name] += 1
            if not ok:
                check_failures[name] += 1
    return {
        "total": len(scores),
        "passed": passed,
        "accuracy": round(passed / len(scores), 4) if scores else 0,
        "checks": {
            name: round(1 - check_failures[name] / total, 4)
            for name, total in sorted(check_totals.items())
        },
        "failures": [
            {
                "conversation_id": score.conversation_id,
                "errors": score.errors,
            }
            for score in scores
            if not score.passed
        ],
    }

def gold_to_result(conversation: dict[str, Any]) -> dict[str, Any]:
    gold = conversation["gold"]
    action = gold["action"]
    result = {
        "action": action,
        "day_offset": gold.get("day_offset"),
        "slot": gold.get("slot"),
        "line1": gold.get("line1"),
        "landmark": gold.get("landmark"),
        "pincode": gold.get("pincode"),
        "rejected_pincodes": (
            [gold["must_reject_pincode"]] if gold.get("must_reject_pincode") else []
        ),
        "replies": [],
        "tool_calls": [],
        "escalated": action == "no_reply",
    }
    if action in {"reattempt", "address_update", "prepaid", "rto"}:
        tool = {"reattempt": "reattempt", "address_update": "address"}.get(action, action)
        result["tool_calls"] = [{"action": tool, "payload": {}}]
    if action == "opt_out":
        result["tool_calls"] = [{"action": "opt_out", "payload": {}}]
        result["replies"] = ["thank you, you will not receive further messages."]
    return result

def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--conversations", default="pilot/sample_conversations.jsonl")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()

    conversations = load_convo(args.conversations)
    if not args.self_test:
        raise SystemExit("pass --self-test or import evaluate() with an agent runner")
    scores = asyncio.run(
        evaluate(conversations, lambda conv: gold_to_result(conv))
    )
    print(json.dumps(summarize(scores), indent=2))


if __name__ == "__main__":
    main()
