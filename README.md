# Dellivery Rescue

Failed delivery is not just a logistics miss. It is a customer waiting, a support team chasing, and an order sliding into RTO.

Dellivery Rescue is our FDE-on-ops answer to that problem: catch the NDR early, talk to the customer on Telegram, confirm the right fix, and write it back to TMS safely.

- live app: `https://dellivery-rox.onrender.com/health`
- ops console: `https://dellivery-rox.onrender.com/ops`
- Telegram bot: `https://t.me/acciRox_bot`

## The problem

When a delivery fails, the clock starts. If the customer is not reached fast, the courier moves on and the shipment heads toward return-to-origin.

The ops desk was doing this manually from spreadsheets: slow follow-ups, mixed languages, wrong addresses, COD confusion, and risky TMS updates.

## How we worked on it

We treated this like an ops problem, not just a chatbot problem.

- Started from the real pilot inputs: TMS API behavior, NDR events, and 300 sample customer conversations.
- Built the smallest useful loop first: ingest case -> message customer -> understand reply -> confirm action -> write to TMS.
- Tested against the sandbox TMS and fixed failures as they showed up (rate limits, bad pincode, LLM 429, duplicate write risk).
- Kept the system demoable on hosted infra: Render + Supabase + Telegram + OpenRouter.

## What we kept in mind

- **Speed matters.** Every delayed reply makes RTO more likely.
- **Ops safety matters more than a clever reply.** A wrong write is worse than no write.
- **Customers speak the way they speak.** English, Hindi, Hinglish, Tamil - the bot has to handle that.
- **Trust is fragile.** No fake promises, no discount drama, no leaking PII to model logs.
- **Humans still matter.** Ops can step in, pause the bot, and see the full trail.

## What makesit better

This is not "AI replies to messages". It is an ops workflow with guardrails.

- **Idempotent writes:** reattempt/address/payment/RTO actions use idempotency keys so retries do not double-book.
- **Validation before action:** pincode serviceability, IST date window, no Sunday, slot checks.
- **STOP is real:** opt-out suppresses future outreach.
- **No overpromising:** refund/discount/free-delivery promises are blocked.
- **Fallback over crash:** if LLM/TMS fails, the case is marked for follow-up instead of pretending success.
- **Human takeover:** ops console shows case, messages, events, and write status.

## What it solves

- Faster first response to NDR customers.
- Fewer manual calls for simple reschedule/address/payment cases.
- Safer TMS updates with audit trail.
- Better visibility for ops on what was said, what was decided, and what was written.

## Feature status

- Live: NDR ingest, Telegram conversation flow, multilingual handling, reattempt/address/prepaid/RTO/STOP flows, TMS write-back, ops console, manual job trigger.
- Demo-safe defaults: auto poller off by default; jobs can be triggered manually.
- Not in scope now: console login/auth, WhatsApp production adapter.
