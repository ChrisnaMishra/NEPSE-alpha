# Installation

## Option A: local, SQLite (recommended to start)

See the Quick start in the README. The database file `backend/hub.db` is created automatically.

### Configure
```powershell
Copy-Item .env.example .env      # from the project root, then edit values
```

### Apply migrations and create your login
```powershell
cd backend
alembic upgrade head
python ..\scripts\create_user.py yourname
```
The script asks for the password twice (min 10 characters) without echoing it.

## Option B: Docker Compose (PostgreSQL)

Requires Docker Desktop. The compose file itself has not been run yet (no Docker on the dev
machine), but the same PostgreSQL migrations and test suite run in CI on every push.
After `up`, create your login from the host with `DATABASE_URL` pointing at `localhost:5432`
(same as the seeding step below): `python scripts/create_user.py yourname`.

```powershell
Copy-Item .env.example .env     # set POSTGRES_PASSWORD
docker compose --env-file .env -f infrastructure/docker-compose.yml up --build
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
Keep the project at a short path such as `C:\dev\NEPSE-alpha`, or enable
long paths (Group Policy "Enable Win32 long paths").

## Daily end-of-day run (optional)
After you import or refresh the day's prices, `scripts/daily_run.py` records today's signals
(building the track record), checks alerts and writes printable reports to `data/reports/`.
It uses stored data only and places no orders. To run it every weekday evening with Windows
Task Scheduler (adjust the paths and time):

```powershell
schtasks /Create /TN "NEPSE Alpha daily run" /SC WEEKLY /D MON,TUE,WED,THU,FRI /ST 19:00 /TR "C:\path\to\venv\Scripts\python.exe C:\path\to\NEPSE-alpha\scripts\daily_run.py"
```

NEPSE has traded Monday–Friday since 2026-04-06. Use `MON,TUE,WED,THU,FRI` for a Nepal-only schedule.
