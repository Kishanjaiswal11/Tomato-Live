# Submission preparation

Do not commit .env or .env.evaluation. Configure ENABLE_EVAL_ACTORS and WEBHOOK_SECRET on the evaluation API using the hosting platform settings. Keep the assessment environment isolated from real accounts and payments.

The brief states that submissions close 27 December at 11:59 PM IST. Links lock at submission. Do not submit until independently verified.

1. [Public GitHub repository](https://github.com/Kishanjaiswal11/Tomato-Live)
2. [Live API](https://tomato-live-api-fizh.onrender.com)
3. Configure TLS, proxy forwarding and SSE streaming. Do not expose the database or Redis. Keep the deployment available independently of your laptop through 31 January.
4. Verify /docs, /health/ready, creation of actors, signed payment and tracking from an incognito browser or an external client. Recheck the live bonus before claiming credit.
5. Supply the public GitHub and live URLs. Review and personalize the three lines below, check the AI usage log and only make an authorship declaration you can truthfully confirm.

## Three-line draft

Tomato Live is a FastAPI backend for food delivery with signed payment webhooks and live order tracking.
Celery uses Redis GEO to find nearby riders. PostgreSQL locks and constraints prevent double assignment and enforce rider capacity.
Customers get live ETAs over SSE. A local classifier selects tools that answer questions using order and payment records.
