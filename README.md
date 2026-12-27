# Tomato Live

Tomato Live is a FastAPI backend for food delivery. When a restaurant marks an order ready, a Celery worker offers it to the nearest available rider. The rider has 30 seconds to accept before dispatch tries the next rider. Customers can follow the delivery and ETA over Server-Sent Events (SSE).

PostgreSQL stores orders, payments and assignments. Redis handles rider locations and the Celery queue. See [Architecture](ARCHITECTURE.md) for the state machine and how concurrent assignments are handled.

## Run locally

Start Docker Desktop with Linux containers. Run these commands in PowerShell from the project root with Python 3.13 installed. Skip the first command if you already have `.env`.

```powershell
python scripts/init_env.py
docker compose -f compose.yaml -f compose.backend.yaml build api
docker compose -f compose.yaml -f compose.backend.yaml run --rm api python -m alembic upgrade head
docker compose -f compose.yaml -f compose.backend.yaml up -d --wait
```

Open [Swagger UI](http://127.0.0.1:8000/docs). [Readiness](http://127.0.0.1:8000/health/ready) should return `{"postgres":true,"redis":true}`.

The setup script generates local secrets from [.env.example](.env.example). Keep `.env` private. PostgreSQL listens on host port `5433` and Redis on `6380`.

For daily use, repeat the last command. Add `--build` after code changes. To stop the stack, run `docker compose -f compose.yaml -f compose.backend.yaml stop`.

## Test logins

There are no default passwords. In Swagger, create a customer with `POST /api/auth/register` and log in with the same JSON at `POST /api/auth/login`. Use a password of 12–128 characters. Paste just the `access_token` into **Authorize**, then check `GET /api/auth/me`.

Create other roles from a trusted terminal. Each command prompts for a password.

```powershell
docker compose -f compose.yaml -f compose.backend.yaml exec api python -m app.create_user restaurant kitchen01 --lat 12.97 --lng 77.59
docker compose -f compose.yaml -f compose.backend.yaml exec api python -m app.create_user rider courier01 --capacity 2
docker compose -f compose.yaml -f compose.backend.yaml exec api python -m app.create_user admin operator01
```

## Try an order

1. As the customer, call `POST /api/orders` with a unique `Idempotency-Key` header. Replace the restaurant ID below. The total is in minor currency units.

   ```json
   {"restaurant_id":"<restaurant-uuid>","total":500,"delivery":{"lat":12.98,"lng":77.60}}
   ```

2. To simulate payment, install the Python dependencies below and run `python scripts/sign_payment.py <order-uuid> 500`. Send the printed JSON unchanged with the printed `X-Signature` header to `POST /api/payments/webhook` within five minutes.
3. As the rider, send `{"lat":12.97,"lng":77.59}` to `POST /api/riders/{id}/location` every five seconds. Riders go offline after 60 seconds of silence.
4. As the restaurant, send `{"status":"ACCEPTED"}` and then `{"status":"READY"}` to `POST /api/orders/{id}/status`.
5. As the rider, check `GET /api/riders/{id}/offers`, then call `POST /api/riders/{id}/offers/{offerId}/accept`. Use the order status endpoint for `PICKED_UP` and `DELIVERED`.

During delivery, the customer can stream updates with their token and order ID.

```powershell
curl.exe -N -H "Authorization: Bearer <customer-token>" "http://127.0.0.1:8000/api/orders/<order-uuid>/track"
```

## Development and tests

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e ".[test]"
python -m pytest -q
```

The default suite uses local PostgreSQL and Redis. To run without either service, use `python -m pytest -m "not integration"`. For API auto-reload, stop just the Docker API with `docker compose -f compose.yaml -f compose.backend.yaml stop api`, then run `fastapi dev`.

### Dispatch simulator

Use a separate PowerShell window with the virtual environment activated. The following commands create a separate Compose project and write test orders to its own database.

```powershell
$env:COMPOSE_PROJECT_NAME = "tomato-tests"
$env:API_PORT = "8011"
$env:POSTGRES_PORT = "5443"
$env:REDIS_PORT = "6390"
$env:ENABLE_EVAL_ACTORS = "true"
$env:TOMATO_LIVE_TEST_URL = "http://127.0.0.1:8011"
docker compose -f compose.yaml -f compose.backend.yaml run --rm api python -m alembic upgrade head
docker compose -f compose.yaml -f compose.backend.yaml up -d --wait
python -m pytest -q
python scripts/simulator.py --base $env:TOMATO_LIVE_TEST_URL
docker compose -f compose.yaml -f compose.backend.yaml down
```

This enables the live race tests and simulates 200 orders with 100 moving riders. For the larger run, append `--orders 300 --seconds 103` to the simulator command.

## Feature status

Order management, signed payments, dispatch, tracking and customer support are implemented locally. `POST /api/support/ask` uses a local classifier to select `get_order_status` or `explain_delay` and reads the customer's order data. Support requests are rate limited. Route batching and surge-aware dispatch are not implemented.

[Live API](https://tomato-live-api-fizh.onrender.com) · [Swagger UI](https://tomato-live-api-fizh.onrender.com/docs) · [Readiness](https://tomato-live-api-fizh.onrender.com/health/ready) · [Local test results](VERIFICATION.md)

## Render evaluation setup

[render.yaml](render.yaml) runs migrations, FastAPI, a Celery worker and Beat on one free web instance backed by private Render Key Value. All three processes pause when the instance sleeps. Use synthetic data only. This profile enables the public `POST /api/eval/actors` endpoint.

1. On an existing Render Postgres instance in Singapore, use the external host, existing database name and owner username from **Info → Connections**. Enter the existing owner's password at each `Password:` prompt, including on reconnect. Choose a new password only when prompted for `tomato_live_app`. If the reconnect failed after `CREATE DATABASE`, run the command again with `tomato_live` as the existing database.

   ```powershell
   psql -X -W -h (Read-Host "External host") -U (Read-Host "Owner username") -d "dbname=$(Read-Host 'Existing database') sslmode=require" -f scripts/render_db.sql
   ```

2. Create a Render Blueprint from this repository. Supply the **internal** hostname as `POSTGRES_HOST`, the new login's password as `POSTGRES_PASSWORD`, and the assessment test value as `WEBHOOK_SECRET`. The app migrates only `tomato_live`. The databases share instance capacity and expiry.
3. Verify both resources are free before applying. Check `/health/ready` and `/docs` on the generated URL, then test an order through delivery.

## AI usage log

27 Dec 2026 — Codex helped interpret the brief, implemented the API, database migrations, dispatch and tracking, wrote tests and the simulator, and assisted with Docker setup, verification and documentation.
