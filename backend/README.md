# LearnMate backend

The backend is a FastAPI REST API with a persistent SQLite database. It provides account registration/login, user-owned learning data, private study-material uploads, classroom workflows, and evidence-based practice. AI requests use the server-side provider selected by `AI_PROVIDER`; `/api/ai/status` reports configuration without exposing credentials, but does not check live provider availability.

See the project [README](../README.md) for run commands, [API reference](../docs/API.md), and [integration setup](../docs/INTEGRATIONS.md).
