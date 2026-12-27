# Tomato Live assessment checklist

Source is the supplied Round 2 brief. The contract and acceptance targets below come from that brief. Component names, storage designs and verification methods are proposals. Check a row only after implementation and successful verification, recording the command or manual check, environment, date, commit and result in the evidence section. Reopen on regression. Never record tokens or secrets.

## Required API and behavior

Paths use the brief's parameter notation. FastAPI will expose equivalent OpenAPI path parameters. No version prefix. Each test includes the stated positive result and applicable invalid input, unauthenticated, wrong-role and wrong-owner cases.

| Done | ID and requirement | Proposed API and implementation | Storage | Verification |
|---|---|---|---|---|
| [x] | M1 JWT for customer, restaurant, rider, admin on identity routes | Bearer dependency and self/admin policy | Users, roles | Exercised four roles, invalid signature, expired token, cross-account IDs |
| [x] | M1 Input validation and common error format on Phase 2 routes | Schemas and exception handlers including framework errors | Capacity, role, coordinate and username constraints | Invalid coordinates, payloads, forbidden actions and conflicts |
| [x] | M1 Apply authorization and validation to future business APIs and streams | Scope records to the requesting actor | Actor relationships | Verify per endpoint when introduced |
| [x] | Local evaluator actor contract | POST /api/eval/actors flag on and off | Users and starting coordinates | Exact response fields, counts, proximity, capacity, tokens |
| [x] | Contract OpenAPI at /docs | FastAPI docs and route schemas | None | Load Swagger UI, compare OpenAPI methods, paths, headers and fields to contract |
| [ ] | Hook POST /api/eval/actors enabled by environment flag on evaluation deployment | Seed actors near coordinates and issue usable tokens using exact shapes below | Actor records, capacities, restaurant coordinates, rider GEO if initially online | Disabled locally by default, enabled on deployed target, verify counts, proximity, tokens and capacity |
| [x] | M2 POST /api/orders with Idempotency-Key | Create PLACED order transactionally | Orders and unique customer/key, payload fingerprint | Concurrent and sequential retries create one order, test missing key, conflicting payload and independent customers |
| [x] | Contract GET /api/orders/:id and order JSON | Authorized read, include id, status, total wherever order JSON is returned | Orders | Compare create and read, deny unrelated actor |
| [x] | M2 POST /api/orders/:id/status | Locked transition service for PLACED → ACCEPTED → READY → PICKED_UP → DELIVERED and agreed cancellation rules | Orders, transition history, payment, assignments | Table-test every pair, permission, cancellation, concurrent conflicting updates and capacity release |
| [x] | M6 Only accept after successful payment | Enforce payment gate on all paths into ACCEPTED | Lock order with related payment record | Unpaid acceptance fails, paid flow works, race webhook against acceptance and cancellation |
| [x] | M6 POST /api/payments/webhook | Verify provider signature on raw bytes before effects using deployment secret | Event ID uniqueness, payment and order in same transaction | Signed fixture, altered bytes, malformed or forged signature, stale timestamp, wrong order or amount, concurrent duplicate and replay rejection |
| [x] | M3 POST /api/riders/:id/location every 5 seconds | Validate rider ownership, efficiently update location and freshness | Redis GEO and server timestamp updated atomically | Moving riders, coordinate order, nearest query, sustained 5-second updates |
| [x] | M3 Offline after 60 seconds of silence | Exclude stale riders at lookup and recheck eligibility | Redis freshness timestamp, clean stale GEO entries | Boundary at 59, 60 and 61 seconds, return online after fresh ping |
| [x] | Architecture and M4 READY triggers queued dispatch within seconds | Record work in READY transaction, Celery worker performs search outside HTTP | PostgreSQL outbox, Redis broker | Stop worker, observe no inline dispatch, resume and measure READY-to-offer latency, retry after broker failure |
| [x] | M4 Nearest available eligible rider within radius | Worker searches from restaurant, filters stale, full and previously timed-out riders | Redis GEO, PostgreSQL capacity, offers and assignments | Near vs far, radius edge, offline, full, empty pool, later availability |
| [x] | Hook GET /api/riders/:id/offers | Rider-specific offer listing using exact shape below | Open unexpired offers | Own offers only, expired and accepted offers absent |
| [x] | M4 POST /api/riders/:id/offers/:offerId/accept within 30 seconds, otherwise next rider | Lock and validate owner, state and deadline after waiting, expire and requeue via worker | Offers with deadline and state, assignments | Before, at and after expiry, late worker, next rider, repeated acceptance, timeout race |
| [x] | M4 Never double-assign or exceed capacity | Serialize assignment changes in fixed lock order, enforce one active assignment per order and bounded rider slots | PostgreSQL unique active order and active rider-slot indexes, capacity slots | Independent connections race on one order and final slot, inspect history and committed invariants |
| [x] | Local M5 tracking | Authenticated SSE snapshot, updated ETA and terminal status | PostgreSQL and Redis | HTTP stream test, movement, ETA and ownership |
| [ ] | M5 GET /api/orders/:id/track via SSE | Authorize customer ownership, initial snapshot and live location, status and changing ETA | PostgreSQL status and assignment, Redis location and event notifications, destination and timestamps | Real streaming client through deployed proxy, motion, status changes, plausible ETA, reconnect, no cross-order leaks |
| [x] | M7 POST /api/support/ask | Actual model tool calls for “where is my order?” and “why is it late?”, scope tools to customer, render only supported facts | Order, events, rider freshness, ETA and relevant payment facts | Live model and tool traces against known data, missing evidence, adversarial requests, unauthorized order, provider outage |
| [x] | M7 Classify delay reasons for ops | Ground classification in observed facts, expose through agreed ops interface | Delay evidence and classification | Known causes, ambiguous evidence, unknown cause, ops access |

### Exact evaluator data contracts

- Actor input `{"riders": n, "restaurants": n, "customers": n, "near": {"lat": number, "lng": number}, "rider_capacity": 2}`. Output `{"riders":[{"id":…,"token":…,"capacity":…}],"restaurants":[{"id":…,"token":…}],"customers":[{"id":…,"token":…}]}`.
- Offer list `{"offers":[{"offer_id":…,"order_id":…}]}`.
- Webhook `{"id":…,"type":"payment.succeeded","data":{"order_id":…,"amount":…}}`. Header `X-Signature: t=<unix seconds>,v1=<hex HMAC-SHA256(secret, "<t>.<raw body>")>`. Configure the exact shared test secret from the brief only in deployment settings. Do not commit it. Reject replays and prevent repeated effects.
- Preserve required tool names exactly. Names are absent from the supplied text. Obtain any additional contract before finalizing.

## Evaluation and submission

| Done | Requirement | Implementation or surface | Data and verification |
|---|---|---|---|
| [ ] | One city, 50,000 orders/day context, nearest free rider within seconds | Instrument queue delay and offer latency separately from rider response | Report measured throughput and latency under load, no invented SLA |
| [x] | Local evaluator-scale workload | Simulator via real HTTP and Celery | Order, offer and history audit | 300 completed, zero double assignments or capacity violations |
| [ ] | Evaluator workload of 100 riders and 300 orders in 2 minutes | Exercise API, queue, workers and live stores | Record assignments, capacity, duplicates, errors and latency, require zero double assignment and no overload |
| [ ] | Engineering tests, deployment and documentation | Run automated suite and live smoke checks | Record versions and results, verify hooks and docs remotely |
| [x] | Public GitHub repo created after unlock, 21 Dec 12 AM | Public repository created 27 Dec 2026, 21:03 IST | Anonymous access verified. No private env files or exact matches for the five configured secret values across three commits. |
| [ ] | Live working URL without operator until 31 Jan | Host API, worker, data stores and AI access independently of laptop | Incognito smoke test, monitor availability through required date |
| [ ] | README.md and .env.example | Setup, test logins, feature status, AI usage log, tracking instructions | Fresh clone setup and test login without committing secrets |
| [x] | Local documentation | README.md, ARCHITECTURE.md, .env.example and SUBMISSION.md | Reviewed against local build |
| [ ] | ARCHITECTURE.md | Diagram, data model, trade-offs | Compare documentation to deployed services and schema |
| [ ] | Submission closes Sun 27 Dec 11:59 PM IST, links lock | Public repository and live URLs, three lines within 600 characters covering what, how and next | Check links and length before submission, user confirms truthful authorship and understanding |
| [x] | Walkthrough | Explain double-assignment protection, late acceptance and location-write scaling | Demonstrate with races, expiry and load results |

Rubric out of 100 — API/auth 10, state/idempotency 15, locations 10, concurrent dispatch 20, live tracking/ETA 15, webhook 10, AI 10, engineering 10. Brief lists +30 for any working live bonus. Stacking is unspecified.

## Optional scope

| Done | Priority | Implementation and data | Verification |
|---|---|---|---|
| [x] | G1 Good to have, also requested engineering standard | Dispatch integration tests with real PostgreSQL and Redis | Concurrent workers and API calls, verify committed records |
| [x] | G2 Good to have | Simulator script via actor, order, webhook, rider and offer APIs | 200 orders and 100 moving riders, separate from evaluator workload |
| [ ] | Bonus batching | Dispatch two compatible orders on one route, store route and stops | Demonstrate both deliveries on one route live, respect capacity |
| [ ] | Bonus surge | Demand-aware dispatch policy with area demand and supply data | Demonstrate changed assignment under surge live |
| [x] | Local support rate limit | Fixed window per customer | Atomic Redis counters | Independent callers, expiry and live HTTP 429 |
| [ ] | Bonus rate limiting | API limits backed by atomic Redis counters | Live burst, rejection, isolation and recovery without breaking evaluator |
| [ ] | Optional frontend | Client of existing API and SSE, no additional store | Browser flow if selected |

## Inferred engineering needs and proposed decisions

- One modular FastAPI codebase with separate Celery process keeps the required queue boundary without deploying independent microservices. Routes handle HTTP, services own policy and transactions. SQLAlchemy 2 and Alembic manage PostgreSQL schema changes.
- A transactional outbox closes the gap between committing READY and publishing to Redis. Direct publication can lose work on failure. Retry delivery and recover overdue offers from persisted deadlines. Deduplicate repeated jobs by checking persisted state.
- Redis GEO matches frequent pings and the requested stack. PostGIS could also search by distance but would put every ping on the persistent database. GEO membership alone does not imply freshness. Fail safely if freshness cannot be established.
- Database constraints and locks protect capacity even across worker processes. In-memory locks cannot. Recheck expiry against database wall time after acquiring locks. Release occupied slots on terminal transitions.
- SSE fits one-way updates. WebSockets are allowed but introduce an unnecessary bidirectional protocol. Refresh snapshots after reconnect or lost notifications. ETA needs coordinates, distance, time and a documented speed or routing model. Delay requires a baseline.
- Use constant-time signature comparison, timestamp validation and durable event deduplication. Signatures alone cannot prevent replay. A repeated request must not create a second payment.
- Tool-backed support with validated structured facts allows an unknown answer if evidence is missing. Free-form model output alone cannot guarantee correct order status.
- Keep local ports 5433 and 6380 and modest memory limits per user preference. These are local choices, not assessment constraints. Use separate deployment settings for the evaluator.

## Implemented defaults and remaining decisions

See ARCHITECTURE.md for local policies, including explicit restaurant acceptance, cancellation before READY, capacity reservations, the five-minute webhook window and delay thresholds. The supplied assessment did not include exact AI tool names, so the local tools are get_order_status and explain_delay. Coordinates, totals and request bodies are documented in README.md. Publication and live verification are reserved for the user.

## Evidence

27 Dec 2026. The local review passed 36 tests on isolated PostgreSQL and Redis, including the live API, worker, SSE and evaluator profile. All 300 orders completed in 111.1 seconds and 200 in 73 seconds. Docker image build and configuration checks passed. The subsequent Docker runtime check verified all five services, database readiness and scheduled dispatch activity. Public activation, independent evaluation, uptime and submission are outstanding.

27 Dec 2026, 23:02 IST. The [public repository](https://github.com/Kishanjaiswal11/Tomato-Live), README and ARCHITECTURE.md were readable without authentication. The [deployed API](https://tomato-live-api-fizh.onrender.com), Swagger and readiness endpoints returned HTTP 200. Readiness reported both PostgreSQL and Redis available. This check does not establish live load performance or continued availability through 31 January.

See [local verification](VERIFICATION.md) for local measurements. Never store credentials, customer tokens or signed webhook examples in the repository.
