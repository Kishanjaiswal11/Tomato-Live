# Submission preparation

Do not commit .env or .env.evaluation. Configure ENABLE_EVAL_ACTORS and WEBHOOK_SECRET on the evaluation API using the hosting platform settings. Keep the assessment environment isolated from real accounts and payments.

The brief states that submissions close 27 December at 11:59 PM IST. Links lock at submission. Do not submit until independently verified.

1. Create a new public GitHub repository after the unlock time. Inspect the files and history for secrets before pushing. The local repository has no remote configured by Codex.
2. Set up a host with persistent PostgreSQL and Redis volumes plus API, worker and one Beat process. Use the Docker instructions in README.md. Set unique application secrets and the exact assessment webhook secret in deployment settings. Enable ENABLE_EVAL_ACTORS only on the evaluation deployment.
3. Configure TLS, proxy forwarding and SSE streaming. Do not expose the database or Redis. Keep the deployment available independently of your laptop through 31 January.
4. Verify /docs, /health/ready, creation of actors, signed payment and tracking from an incognito browser or an external client. Recheck the live bonus before claiming credit.
5. Supply the public GitHub and live URLs. Review and personalize the three lines below, check the AI usage log and only make an authorship declaration you can truthfully confirm.

## Three-line draft

Tomato Live creates paid orders, dispatches nearby riders and streams live delivery progress with ETA.
FastAPI, PostgreSQL constraints, Redis GEO and Celery protect assignments. A local classifier calls order tools for support.
Next I would add travel-time routing, payment reconciliation and targeted load tests for large numbers of tracking streams.
