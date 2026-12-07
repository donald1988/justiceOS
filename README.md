# JusticeOS

JusticeOS is a U.S.-first, international-ready legal operating platform. This repository currently contains the Phase 1A technical foundation only; no identity, organization, client, matter, document, or legal workflow has been implemented.

## Local Development

1. Create a `.env` file at the repository root (it is git-ignored) and set at least `MYSQL_PASSWORD`. This single file configures the backend, the frontend and docker compose; every other setting has a working local default, listed in `backend/config/settings/base.py`.
2. Install Docker Desktop and start it.
3. Run `docker compose up --build`.
4. Visit `http://localhost:3000` for the web application, `http://localhost:8000/health/live/` for API liveness, and `http://localhost:8000/api/docs/` for OpenAPI documentation.

For backend-only checks, use the existing virtual environment:

```powershell
cd backend
..\venv\Scripts\python.exe -m pip install -e ".[dev]"
..\venv\Scripts\python.exe manage.py check
..\venv\Scripts\python.exe -m pytest
```

For frontend checks:

```powershell
cd frontend
npm ci
npm run lint
npm run build
```

## Documentation

Phase 0 architecture and security decisions are maintained in [docs](docs). The approved implementation sequence is in [docs/implementation-plan.md](docs/implementation-plan.md).