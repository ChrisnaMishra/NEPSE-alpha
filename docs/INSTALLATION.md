# Installation

## Option A: local, SQLite (recommended to start)

See the Quick start in the README. The database file `backend/hub.db` is created automatically.

### Configure
```powershell
Copy-Item .env.example .env      # from the project root, then edit values
```

### Apply migrations explicitly (optional for SQLite, required for PostgreSQL)
```powershell
cd backend
alembic upgrade head
```

## Option B: Docker Compose (PostgreSQL)

Requires Docker Desktop (not installed on the original dev machine, so this path is untested).

```powershell
Copy-Item .env.example .env     # set POSTGRES_PASSWORD
docker compose up --build
```
Dashboard: http://localhost:8080 · API: http://localhost:8000/docs.
Seed demo data from the host (with the backend venv active):
```powershell
$env:DATABASE_URL = "postgresql+psycopg://hub:<your POSTGRES_PASSWORD>@localhost:5432/hub"
pip install -r backend/requirements-postgres.txt
python scripts/seed_demo.py
```

## Local PostgreSQL without Docker
```powershell
pip install -r requirements-postgres.txt
$env:DATABASE_URL = "postgresql+psycopg://hub:PASSWORD@localhost:5432/hub"
alembic upgrade head
```

## Windows path-length note
Very deep folders can exceed Windows' 260-character path limit and break `pip`/`venv`.
Keep the project at a short path such as `C:\dev\ai-trading-intelligence-hub`, or enable
long paths (Group Policy "Enable Win32 long paths").
