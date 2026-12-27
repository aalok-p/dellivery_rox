# Architecture

![Dellivery Rescue Architecture](docs/tms_arch.png)

## Overview

Dellivery Rescue is a small ops system for failed-delivery (NDR) recovery.

The input is an NDR event from TMS. The output is a safe TMS update: reattempt scheduled, address corrected, prepaid selected, RTO marked, or customer opted out.

Between input and output, the system talks to the customer on Telegram, understands their reply, validates the requested action, asks for confirmation, and records every step for ops.

## Components

**1. TMS (source of truth)**
- Dellivery TMS exposes NDRs, shipment details, pincode serviceability, and write APIs.
- We ingest NDRs through webhook/polling and send back confirmed actions through idempotent write calls.

**2. FastAPI service**
- Receives TMS webhooks (`/webhooks/tms`) and Telegram webhooks (`/webhooks/telegram`).
- Runs the orchestrator, scheduler jobs, and ops APIs.
- Exposes health (`/health`) and ops console (`/ops`).

**3. Supabase Postgres**
- Stores cases, messages, events, write intents, and suppression records.
- Gives ops a full audit trail of what happened.

**4. Orchestrator + policy layer**
- Detects STOP first.
- Extracts intent from customer text (English/Hindi/Hinglish/Tamil).
- Applies rules before any write: valid date window (today to +3 days, IST, no Sunday), valid slot, serviceable pincode, required address fields.
- Blocks forbidden promises (refund/discount/free delivery).
- Moves case through states: new -> contacted -> awaiting reply -> confirming -> writing -> resolved/escalated.

**5. LLM (OpenRouter)**
- Used only for intent/language extraction.
- Customer PII is redacted before LLM input.
- If LLM fails (rate limit/error), bot sends a safe fallback message instead of crashing.

**6. Write outbox**
- Every TMS action is queued as a write intent with an idempotency key.
- Writes are locked per AWB and retried/reconciled safely.
- Prevents duplicate reattempt/address/payment updates.

**7. Telegram channel**
- Customer enters through a signed `/start <case_token>` link.
- Bot sends contact, reminder, confirmation, and outcome messages.
- STOP is honored immediately.

**8. Ops console**
- Shows cases, conversation, events, and write-intent status.
- Lets ops take over paused cases and trigger jobs manually.

## End-to-end flow

```mermaid
flowchart TD
    A[TMS NDR event] --> B[Create case in Supabase]
    B --> C[Telegram message to customer]
    C --> D[Customer replies]
    D --> E[Understand intent + validate]
    E --> F[Confirm action]
    F --> G[Safe TMS write]
    G --> H{Success?}
    H -->|Yes| I[Case resolved]
    H -->|No| J[Escalated to ops]
    I --> K[Ops console]
    J --> K
```
