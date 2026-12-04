# Deployment notes

LearnMate has not been deployed and has no public URL yet.

Before a public launch:

1. Deploy the FastAPI app to a Python ASGI host with HTTPS and a supported Python runtime.
2. Replace local SQLite with managed PostgreSQL and local upload disk with private durable object storage.
3. Set `APP_ENV=production`, `DATABASE_PATH`/database connection, upload storage settings, `OPENAI_API_KEY`, and `OPENAI_MODEL` in the host's secret manager.
4. Set `ALLOWED_ORIGINS` to the exact HTTPS frontend origin. Never use `*` with credentialed cookies.
5. Configure secure cookies, backups, retention/deletion policy, request-size limits, rate limits, monitoring, and database migrations.
6. Run migrations and the production integration test before publishing the frontend URL.

No hosting accounts or deployment URL have been created. Hosting/provider selection and budget limits must be decided before deployment.
