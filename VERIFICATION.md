# Local verification · 27 December 2026 IST

## Docker runtime recheck

27 December 2026 IST. Docker Desktop started with 7,572 MiB free on C:. The main Compose stack started with the existing image and volumes. The temporary review services were stopped. The following results cover local runtime health. The load tests below were not repeated during this recheck.

| Check | Result |
|---|---|
| Docker Desktop status and engine | Running, Linux engine 29.9.3 |
| Compose up with --wait | Five services running. API, PostgreSQL and Redis healthy |
| PostgreSQL on 5433 | SELECT 1 returned 1. Revision 0004, alembic check found no schema drift |
| Redis on 6380 | Authenticated PING returned PONG |
| API on 8000 | /health/ready returned 200 with both dependencies true. /docs returned 200 |
| Beat and Celery worker | Scheduled tomato.dispatch count rose from 29 to 34 |
| Logs | Six early PostgreSQL connection attempts during startup. No error matches in the follow-up 20-second window |

## Earlier review after cleanup

Docker Desktop stopped during a fresh migration with C: almost full. The following checks used the project virtual environment, an isolated PostgreSQL 18 cluster and portable Redis 7.4.11 on D:, Uvicorn, Celery with two threads and Celery Beat. The Windows Redis archive matched its published SHA-256 digest. Temporary services used loopback ports 5443, 6390 and 8011. No public deployment was tested.

| Check | Expected | Result |
|---|---|---|
| Alembic upgrade, current and check | Empty database migrates to head | PASS, 0004 (head), no pending upgrade operations |
| Ruff check and format --check over app, scripts, tests and alembic | No issues | PASS, 50 files |
| pip check | All package requirements resolved | PASS |
| pytest -q --tb=short -p no:cacheprovider including opt-in HTTP tests | No skipped or failing checks | PASS, 36 passed in 20.79 seconds, one Starlette TestClient deprecation warning |
| GET /docs, /openapi.json, /health/ready | Swagger, route coverage, connected stores | PASS, 200, 18 paths and both stores ready |
| Git ignore and local configured-value comparison | No matching secret values in candidate repository files | PASS for .env and .env.evaluation, five configured values, 64 candidate files, no commits or remote |
| Compose config and evaluator integration | Default hook off, assessment hook on, key from brief | PASS, both profiles validated. The isolated API and signing clients used the assessment key. |

Additional coverage includes expiration across repeated rider rotations, a rider moving outside the radius before reservation, stale location at acceptance, rejection of setting PLACED, malformed or oversized payment input, token response caching and agreement between ops delay classification and customer support. The dispatch movement test changes the real Redis position between lookup and reservation.

| Final simulator run | Delivered | Duration | Active riders sending pings | Riders serving | p95 / max first offer | Duplicate assignments | Capacity violations |
|---|---:|---:|---:|---:|---|---:|---:|
| --orders 300 --seconds 100 | 300 | 111.1 s | 100 | 31 | 0.88 / 1.04 s | 0 | 0 |
| --orders 200 --seconds 65 | 200 | 73.0 s | 100 | 26 | 0.91 / 1.03 s | 0 | 0 |

Peak occupancy was two slots for a configured capacity of two. PostgreSQL history was audited by run ID, counting accepted offers per order, measuring from READY to the first offer, and comparing overlapping reservations with capacity for each rider. This checks local synthetic traffic, not 50,000 orders over a full day or official evaluator performance.

## Earlier verification environment

Windows, Python 3.13, Docker Desktop, PostgreSQL 17, Redis 7.4, FastAPI, Celery worker with two threads and a single scheduler. Local working tree before a first project commit. No public deployment or official evaluator was used. Earlier phase reports were consolidated here. The Docker measurements in this section predate the final review.

## Earlier Docker verification by phase

| Phase | Executed command or check | Expected | Observed |
|---|---|---|---|
| 3 | alembic upgrade head, pytest tests/test_orders.py tests/test_identity.py | Unique customer key, rejection of invalid transitions and access | PASS, 13 passed. Later added 36-pair transition table check. |
| 4 | pytest tests/test_payments.py tests/test_orders.py | Signed payment gate, altered or stale body and replay rejection | PASS, 3 passed. Paid cancellation added to final suite. |
| 5 | pytest tests/test_locations.py | Real GEO update, distance, freshness boundary and ownership | PASS, 1 passed |
| 6 | pytest tests/test_dispatch.py, alembic check | Expiry, capacity, assignment, delivery release, matching schema | PASS, 1 passed and No new upgrade operations detected. |
| 6 | python -m celery -A app.tasks:celery inspect ping inside worker | Worker connected | PASS, pong, 1 node online |
| 7 | pytest tests/test_tracking.py | Owner-only stream, movement changes ETA | PASS, 2 passed. Live network stream verified in Phase 9. |
| 8 | pytest tests/test_support.py | Actual model routing, known facts, no invented delay, ownership and ops labels | PASS, 3 passed before adding the rate test |
| 9 | pytest tests/test_parallel.py | Four independent transactions, two READY orders and one slot | PASS, one open reservation. Transactions committed and test rows removed. |
| 9 | pytest tests/test_live.py | Five parallel creation, payment and acceptance attempts, SSE through HTTP | PASS, one order per key, one webhook success and four conflicts, consistent rider. Received READY, PICKED_UP, reduced ETA after movement and DELIVERED. |
| 10 | Docker build, empty test volumes, alembic upgrade head, compose up --wait | API, Beat, worker and stores operate together | PASS locally. API docs returned 200, OpenAPI had 18 paths. |
| 11 | In-process and HTTP rate limits | Successful requests up to quota, next 429, Retry-After and separate user quota | PASS. Expiry recovery also exercised by expiring the test key. |
| All | python -m pytest -q --tb=short with live settings, twice consecutively | Full local suite with no skipped tests | PASS, 32 passed, 1 warning in 16.32s and 32 passed, 1 warning in 16.17s |

Starlette warns that the current HTTPX integration with TestClient is deprecated. During a previous repeated run one race test failed because the preceding test's rider was still online at the same location. Offer history showed the previous rider had received the offer. The race and simulation use a fresh geographic area per run now. Two subsequent full runs passed.

## Recovery test

With an isolated API, two fresh riders and paid order, stopped just the worker via docker compose stop worker. READY persisted with no offers after two seconds. Restarted the worker and saw the nearest rider's offer. Let it expire. The second rider's offer was observed 32.2 seconds after observing the first, including polling and scheduling. The first offer was rejected with HTTP 409, the second was accepted and the order delivered. The database expiry interval itself is 30 seconds and is checked on acceptance.

## Simulator evidence

Ran scripts/simulator.py inside the disposable API container against its loopback HTTP port, with 100 riders pinging every 5 seconds and capacity 2. The simulator signs real assessment-format test events with the local secret and uses public endpoints throughout.

| Run | Orders delivered | Wall time incl. polling | Distinct serving riders | p95 READY to first offer | Peak occupied slots per rider | Duplicate assignments / capacity violations |
|---|---:|---:|---:|---:|---:|---|
| --orders 300 --seconds 103 | 300 | 110.0s | 25 | 1.03s | 2 | 0 / 0 |
| --orders 200 --seconds 55 after isolation change | 200 | 62.3s | 17 | 0.89s | 2 | 0 / 0 |

The initial 200-order run also completed in 95.0s with 10 expired offers retried. Numbers come from simulator output and SQL over orders, READY history, offers and deliveries. Checked for multiple accepted offers per order and computed concurrent occupation by summing slot acquisitions and releases over each rider's timeline. The 300-order run preceded the support quota and simulator isolation updates. These are local synthetic measurements, not an independent production or evaluator result.

## Repeat in a dedicated test stack

Start Docker Desktop, use the repository root and an activated project environment. Choose unused test ports. These settings override local ports in this PowerShell session. Use an empty test project or choose a fresh Compose project name. Never target production.

```powershell
$env:POSTGRES_PORT="5443"
$env:REDIS_PORT="6390"
$env:API_PORT="8011"
$env:ENABLE_EVAL_ACTORS="true"
$env:TOMATO_LIVE_TEST_URL="http://127.0.0.1:8011"
docker compose -f compose.yaml -f compose.backend.yaml -p tomato-live-check build api
docker compose -f compose.yaml -f compose.backend.yaml -p tomato-live-check up -d --wait postgres redis
docker compose -f compose.yaml -f compose.backend.yaml -p tomato-live-check run --rm --no-deps api python -m alembic upgrade head
docker compose -f compose.yaml -f compose.backend.yaml -p tomato-live-check up -d --no-build --wait
python -m pytest -q --tb=short
Get-Content -Raw -Encoding UTF8 scripts/simulator.py | docker compose -f compose.yaml -f compose.backend.yaml -p tomato-live-check exec -T api python - --orders 300 --seconds 103
docker compose -f compose.yaml -f compose.backend.yaml -p tomato-live-check down
```

The commands above use the development webhook key consistently on both sides. To use the evaluator profile, supply its two overrides to both the API and the signing client through their environment. Close that shell to discard port overrides. The test volumes persist. Public URL, evaluation webhook key, long-term uptime, external SSE proxy, public GitHub, hidden grading criteria and submission remain unverified.
