# Security

* Secrets live only in `.env` (git-ignored). `.env.example` holds placeholders.
* No real-money execution path exists; `REAL_TRADING_ENABLED = False` is a constant, not config.
* Input validation: Pydantic models with bounds; symbol regex `^[A-Za-z0-9\-\.&_]{1,32}$`;
  CSV uploads capped at 10 MB and parsed as data only.
* SQL access goes through SQLAlchemy (parameterised).
* CORS limited to the configured dev origins; methods GET/POST/DELETE only.
* Docker binds ports to `127.0.0.1` only. Containers run as non-root.
* Dependency checks: `pip-audit -r backend/requirements.txt` and `npm audit` (both run in CI).

## Known gaps (do not expose to the internet yet)
* **No authentication yet.** The app is single-user and meant for localhost. Add auth
  (roadmap Phase 2) before any network exposure.
* No rate limiting or audit log yet.
