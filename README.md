# Tomato Live

Local food-delivery backend with JWT roles, paid order transitions, Celery dispatch, Redis GEO, SSE tracking and model-selected support tools. Publication is pending. See [architecture](ARCHITECTURE.md), [checks](VERIFICATION.md), [assessment checklist](REQUIREMENTS.md) and [submission](SUBMISSION.md).

## Feature status

| Scope | Status |
|---|---|
| M1-M7 | Local implementation, including two model-selected support tools |
| G1 and G2 | PostgreSQL race tests and a 100-rider simulator |
| Bonus | Redis rate limiting for support. Route batching and surge-aware dispatch are omitted. |
| Publication | Public repository, hosting, live checks and submission are pending |

## Run the full stack with Docker

From the project root with Docker Desktop and Python 3.13, generate credentials once on a fresh checkout. Keep .env private. Skip generation if .env exists. The repository contains a blank .env.example template.

```powershell
python scripts/init_env.py
docker compose -f compose.yaml -f compose.backend.yaml build api
docker compose -f compose.yaml -f compose.backend.yaml run --rm api python -m alembic upgrade head
docker compose -f compose.yaml -f compose.backend.yaml up -d --no-build --wait
```

The same image runs all three processes. For ongoing work rebuild after edits and rerun migrations before startup. The API binds to localhost port 8000. Use API_PORT=8011 in the environment if a separate local server already holds 8000. Check [Swagger](http://127.0.0.1:8000/docs) and /health/ready. PostgreSQL uses host port 5433 and Redis 6380. Stop with `docker compose -f compose.yaml -f compose.backend.yaml down` to preserve named volumes. Deployment requires a public reverse proxy with TLS, SSE buffering disabled, persistent storage and separately managed secrets. The local Compose setup alone does not give you a public URL.

## Alternative Windows development setup

Use Python 3.13 and Docker Desktop running Linux containers. Run these commands in PowerShell from the directory containing `compose.yaml`. Skip the first two commands if the environment is already installed.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[test]"
```

On a fresh checkout run `python scripts/init_env.py` once if .env is missing. The generator refuses to overwrite an existing file. Keep the database password for as long as the volume exists. The two startup options share the same database.

## Run locally with FastAPI CLI

```powershell
.\.venv\Scripts\Activate.ps1
docker compose -f compose.yaml -f compose.backend.yaml up -d --wait postgres redis
alembic upgrade head
docker compose -f compose.yaml -f compose.backend.yaml build worker
docker compose -f compose.yaml -f compose.backend.yaml up -d --no-build worker beat
fastapi dev
```

Once the services and migrations are current, daily API startup is just `fastapi dev` inside the activated environment. Run one API process. Skip the last command if it is already running. Use [Swagger](http://127.0.0.1:8000/docs) or open a second terminal.
Run migrations before first use and on schema changes. If script activation is blocked, invoke `.\.venv\Scripts\alembic.exe upgrade head` and `.\.venv\Scripts\fastapi.exe dev` directly.

```powershell
Invoke-RestMethod http://127.0.0.1:8000/
Invoke-RestMethod http://127.0.0.1:8000/health
Invoke-RestMethod http://127.0.0.1:8000/health/ready
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe -m pytest -q
```

The root reports application identity. Liveness returns ok even during a database outage. Readiness returns HTTP 200 when both checks pass, or 503 with the failing service set to false. The default tests use local databases, including intentionally invalid test credentials to exercise failures. These can leave an expected failed login in database logs. Run `python -m pytest -m "not integration"` in the activated environment for the API metadata test alone.

## Environment and sensitive configuration

- Store private values in an ignored .env or the host secret manager. Never commit populated configuration, print expanded Compose configuration or reuse JWT and database keys between deployments.
- ENABLE_EVAL_ACTORS defaults to false. For the dedicated evaluation deployment only, enable it and set WEBHOOK_SECRET to the exact test value supplied in the brief. Treat this as a public mock provider. Use synthetic accounts and data only.
- To reproduce the evaluator profile locally, put those two overrides in an ignored .env.evaluation file. Use `docker compose --env-file .env --env-file .env.evaluation -f compose.yaml -f compose.backend.yaml` in place of the base Compose command. Host environment values take precedence. The Python CLI uses .env unless environment variables override it.
- Only the API receives JWT_SECRET and WEBHOOK_SECRET through Compose. Database ports bind to loopback. The local bootstrap PostgreSQL account has elevated privileges. Use dedicated application and migration roles for public hosting.

## Local test logins and evaluator

There are no shared passwords or default admins. In Swagger, use POST /api/auth/register to create a customer with a username (3–64 letters, digits, underscores, dots or hyphens) and a private password (12–128 characters). POST the same JSON to /api/auth/login. Copy only the access_token into Authorize and use GET /api/auth/me. Tokens expire after 60 minutes by default. Log in again after expiry.

Other password accounts are created in a trusted terminal with the environment activated. Each command prompts privately for a password. Use the same login endpoint afterward.

```powershell
python -m app.create_user restaurant kitchen01 --lat 12.97 --lng 77.59
python -m app.create_user rider courier01 --capacity 2
python -m app.create_user admin operator01
```

GET /api/users/{user_id} permits self or admin access. POST /api/eval/actors is an intentionally unauthenticated assessment hook. Set ENABLE_EVAL_ACTORS=true in the evaluator environment and restart the API. Leave it false elsewhere. A valid request while disabled returns 404. Each call creates new token-only identities. No admin can be created through the hook.

```json
{"riders":2,"restaurants":1,"customers":1,"near":{"lat":12.9716,"lng":77.5946},"rider_capacity":2}
```

Counts accept 0–1000 per type per call, with a positive integer capacity. The response contains riders (id, token, capacity), restaurants and customers (id, token). Coordinates are seeded within 0.001 degrees of the supplied point on each axis. These records do not establish live availability. Do not send production secrets to the assessment environment.

## End-to-end API walkthrough

Use Authorization Bearer with the corresponding actor's JWT. Paths use the UUID returned by the previous step. The assessment specifies the routes but leaves most order fields open. These are the implemented conventions.

1. A customer sends POST /api/orders with header `Idempotency-Key` and JSON `{"restaurant_id":"<uuid>","total":500,"delivery":{"lat":12.98,"lng":77.60}}`. Use positive integer minor units. Seeded customers may omit delivery to use their starting point. An identical retry returns the same order ID. A changed request under the same key returns 409. GET /api/orders/{id} is scoped to participants or admin.
2. With the project environment active run `python scripts/sign_payment.py <order-uuid> 500`. POST the exact printed JSON bytes without a newline and the printed X-Signature header to /api/payments/webhook within five minutes. The provider format is `t=<unix seconds>,v1=<hex HMAC-SHA256 of timestamp + period + raw bytes>`. Changing whitespace invalidates the signature. Unpaid acceptance fails. Repeated successful payment events return 409.
3. The owning restaurant sends `{"status":"ACCEPTED"}`, then `{"status":"READY"}` to POST /api/orders/{id}/status. For cancellation rules see the architecture document.
4. The rider sends `{"lat":12.97,"lng":77.59}` every five seconds to POST /api/riders/{id}/location. Redis GEO supports latitudes up to about 85.051 degrees. After 60 seconds without a ping a rider is excluded. The worker checks the configured 5 km radius. Check worker and beat logs if no offers appear.
5. GET /api/riders/{id}/offers returns an offers list containing offer_id and order_id. POST /api/riders/{id}/offers/{offerId}/accept within 30 seconds. The assigned rider posts PICKED_UP then DELIVERED to the status endpoint.
6. The owning customer can open GET /api/orders/{id}/track using a streaming bearer-authenticated client. Example in PowerShell

```powershell
curl.exe -N -H "Authorization: Bearer $env:CUSTOMER_TOKEN" "http://127.0.0.1:8000/api/orders/$env:ORDER_ID/track"
```

Each SSE order event carries order_id, status, rider_id, location and eta_seconds. A null ETA indicates insufficient live data. Reconnect for the latest snapshot.

7. Customers can POST `{"order_id":"<uuid>","question":"Why is it late?"}` or ask where their order is at /api/support/ask. Admins can read GET /api/ops/orders/{id}/delay. The local classifier requires no paid service.

The bonus rate limit permits 20 support requests per customer in a 60-second window by default. SUPPORT_PER_MINUTE controls the quota. HTTP 429 includes Retry-After in seconds. Atomic Redis counters share the quota across processes without affecting location and offer traffic.

## Simulator and integration tests

Use a disposable environment only. The simulator writes actual orders. Run with the same webhook secret, ENABLE_EVAL_ACTORS=true, a running API, Beat and worker. Start on a clean test database to avoid previous riders taking offers.

```powershell
python scripts/simulator.py
python scripts/simulator.py --orders 300 --seconds 103
```

Each run creates 100 moving riders. Allow old riders to age offline for 60 seconds before another run. The default run creates 200 orders. The second targets the evaluation workload. Set TOMATO_LIVE_TEST_URL to the disposable server origin and point POSTGRES_PORT and REDIS_PORT at the matching disposable services for the opt-in live race tests. Run `python -m pytest -q`. Test-only evaluator activation is scoped to test processes.

## Stop and troubleshoot

For a foreground server use Ctrl+C in its terminal. Run `docker compose -f compose.yaml -f compose.backend.yaml down` to stop only this project's infrastructure. Avoid the volume deletion flag unless intentionally erasing local data.

| Symptom | Action |
|---|---|
| No configuration file | Run Get-Location and confirm compose.yaml is in the current folder. |
| Docker API unavailable | Start Docker Desktop, wait for Linux Engine, check docker info. |
| Missing module | Use the .venv interpreter and rerun the installation command. |
| Port occupied | Check docker compose ps and the existing API. Change the affected host port in .env if needed and recreate the service, then restart the API. |
| Readiness 503 | Inspect docker compose logs --tail 30 and check settings. PostgreSQL initializes credentials only on an empty volume. Restore original credentials for an existing volume. |
| Missing passwords | Generate .env on fresh setup. Never share credentials or commit .env. |
| Missing users table | Start PostgreSQL and run alembic upgrade head from the project root. |
| 401 on an authenticated request | Log in again, then set the bearer token in Swagger Authorize. |
| 409 at registration | The normalized username is taken. Log in or choose another name. |

## AI usage log

27 Dec 2026 — Codex assisted with assessment analysis, local Compose setup, FastAPI readiness endpoints, tests, verification and documentation.

27 Dec 2026 — Codex implemented and tested the first migration, JWT accounts, evaluation actor generation, error handling and FastAPI CLI startup.

27 Dec 2026 — Codex implemented orders, payments, location ingestion, dispatch, SSE, the local intent model and tools, simulator, race tests, Docker packaging, deployment guidance and documentation. The final review added dispatch edge cases, evaluator configuration separation, shared test helpers and cleanup.
