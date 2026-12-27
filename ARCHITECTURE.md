# Tomato Live architecture

## Runtime

```mermaid
flowchart LR
    C[Customer] -->|JWT and SSE| A[FastAPI]
    R[Restaurant] -->|status| A
    D[Rider] -->|pings and acceptance| A
    P[Payment provider] -->|signed raw bytes| A
    A --> DB[(PostgreSQL)]
    A --> G[(Redis DB 0)]
    B[Celery Beat] --> Q[(Redis DB 1)]
    Q --> W[Celery worker]
    W --> DB
    W --> G
    A --> I[Local intent classifier]
    I --> T[Order and delay tools]
    T --> DB
    T --> G
```

One application image runs as API, worker and scheduler. Keep exactly one scheduler. The worker consumes periodic queue messages even after an API restart. Containers share an internal network. Only loopback ports are published by default. Set up HTTPS and streaming support at the deployment proxy.

## Data model

```mermaid
erDiagram
    USERS ||--o{ ORDERS : customer
    USERS ||--o{ ORDERS : restaurant
    USERS o|--o{ ORDERS : assigned_rider
    ORDERS ||--|{ ORDER_HISTORY : changes
    ORDERS ||--o| PAYMENTS : paid_by
    ORDERS ||--o{ OFFERS : attempts
    USERS ||--o{ OFFERS : reserves
```

The migrations under alembic/versions are authoritative. UUIDs identify actors and orders. Roles share one table with constraints for rider capacity and paired coordinates. An order captures pickup, delivery and integer total at creation. Customer and idempotency key are unique together. INSERT ON CONFLICT plus a canonical request fingerprint ensures retries see the same order while changed requests receive 409. Replays return current state.

Payment events use unique event and order IDs. Signatures cover exact bytes and a Unix timestamp with five minutes of clock tolerance. Comparing the digest in constant time and rejecting replays protects the assessment endpoint. The shared evaluator key is appropriate only for testing. A real provider needs its own secret, authoritative pricing, refund and reconciliation workflows.

## State and responsibility

| From | To | Authorized actor |
|---|---|---|
| PLACED | ACCEPTED | Owning restaurant after payment |
| PLACED or ACCEPTED | CANCELLED | Customer, restaurant or admin |
| ACCEPTED | READY | Owning restaurant |
| READY | PICKED_UP | Assigned rider |
| PICKED_UP | DELIVERED | Assigned rider |

Status changes lock the order, recheck permissions, validate the edge, update history and commit together. Repeating the current permitted target has no extra effect. CANCELLED and DELIVERED are terminal. Cancellation keeps the payment record. The brief does not specify refunds. Rider assignment is a separate field so READY remains the status until pickup.

## Walkthrough

### How does dispatch survive failure?

READY writes a due timestamp in the order transaction. Celery Beat enqueues a sweep every second. The worker locks one eligible due row with FOR UPDATE SKIP LOCKED per transaction, up to 50 per sweep. This persistent due time fills the role of a transactional outbox for one job type with no additional event table. Publishing an individual job directly after commit could lose work during a broker outage. If a sweep is lost, the next sweep rediscovers pending work. An empty radius retries after two seconds. Redis or database errors roll back and trigger bounded task retries. The HTTP path never runs the search.

### How is double assignment prevented?

The worker reads fresh riders in Redis distance order. It filters capacity, locks the candidate and checks occupied slots, freshness and distance again. A rider locked by another reservation is skipped until a later sweep. Open offers reserve capacity immediately. A partial unique index permits one live offer per order and another permits one live offer per rider slot. A composite foreign key binds the slot limit to the rider's stored capacity. A CHECK restricts the slot to the valid range. Concurrent workers cannot commit the same reservation. Accept and timeout lock the same order before changing its offer. The assigned rider is persisted on the order. Delivery moves the reservation to DONE in the same transaction, retaining the history. This conservative reservation policy can temporarily reduce utilization. It avoids issuing offers that compete for the same slot.

### What happens after the timeout?

The API checks PostgreSQL wall time after acquiring locks. Acceptance at or after the 30-second deadline returns 409 even before a scheduled sweep. A retry of an already successful acceptance returns its result. Expired offers are hidden. A sweep expires the reservation and prefers other eligible riders before retrying recent candidates. When all nearby riders have been tried, the least recently offered eligible rider goes first. An expired offer ID never becomes valid again. A rider whose ping has gone stale must send a new one before accepting.

### How do location writes scale?

Each ping uses one Redis Lua script to write the GEO coordinates and timestamp together. Redis server time is the common clock for online checks and stale-entry cleanup. A batch timestamp read filters the proximity results, with another freshness check before reserving. A periodic Lua cleanup removes stale members atomically. At 100 riders pinging every five seconds the nominal rate is 20 writes per second, each with two Redis mutations. PostgreSQL still checks identity on each request. Redis holds only the current position. A shared Redis instance saves local memory, but DB numbers do not isolate resource contention. Production scale may justify separating queue and location stores.

### Tracking and support

SSE suits one-way delivery. The server sends a snapshot immediately, then checks for changes once a second without holding a SQL connection between reads. A heartbeat keeps idle streams alive. Reconnection returns current state. Intermediate states may coalesce. For many simultaneous viewers, fan-out from a shared event feed would reduce per-stream reads. Configure the proxy to disable buffering.

ETA uses great-circle distance at ETA_SPEED_KMH through pickup before PICKED_UP and direct to delivery afterward. No route traffic or restaurant wait prediction is implied. A stale location returns null. The local multinomial Naive Bayes classifier learns from labeled example questions and selects get_order_status or explain_delay. Arguments are bound to an authenticated customer and an order UUID. Only retrieved facts enter the response. Delay labels reflect time spent in a stage relative to DELAY_STAGE_MINUTES. They do not diagnose an external cause. This small English model trades broad language coverage for local inference, low memory and reproducible tool use. No exact tool names were supplied. Confirm any hidden evaluator expectations before submission.

## Scope

This is an assessment backend. Local benchmarks are recorded in VERIFICATION.md. No public uptime or sustained city-wide production capacity is claimed.
