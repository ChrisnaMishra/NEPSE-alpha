# Security

* Secrets live only in `.env` (git-ignored). `.env.example` holds placeholders.
* **Authentication:** every API route except `/api/health*` and `/api/auth/*` needs a session.
  * Passwords: scrypt (N=2^14, r=8, p=1, 16-byte salt), minimum 10 characters, set via
    `scripts/create_user.py` (never passed on the command line).
  * Sessions: random 256-bit token in an `HttpOnly`, `SameSite=Strict` cookie (`Secure` when
    `COOKIE_SECURE=true`); only its SHA-256 hash is stored; expires after `SESSION_HOURS`.
  * CSRF: writes also require the `X-Requested-With: hub` header (blocked cross-site by CORS).
  * Brute force: 5 failed logins lock the account for 5 minutes; same error for unknown user
    and wrong password.
* No real-money execution path exists; `REAL_TRADING_ENABLED = False` is a constant, not config.
* Input validation: Pydantic models with bounds; symbol regex `^[A-Za-z0-9\-\.&_]{1,32}$`;
  CSV uploads capped at 10 MB and parsed as data only.
* SQL access goes through SQLAlchemy (parameterised).
* CORS limited to the configured dev origins; methods GET/POST/DELETE only.
* Docker binds ports to `127.0.0.1` only. Containers run as non-root.
* Dependency checks: `pip-audit -r backend/requirements.txt` and `npm audit` (both run in CI).

## Known gaps (still keep it on localhost)

**Multi-user access is now fail-closed.** User creation rejects a second account, and authenticated API access returns HTTP 503 if the database already contains another account. This is a temporary single-trusted-user safety lock, not multi-user isolation. Holdings, watchlists, paper accounts, alert rules/events and signal history still need owner IDs, per-user query filters, a data-preserving migration and cross-user authorization tests. Do not expose the app publicly.
* Single user/role only; no role-based authorization yet (needed if multi-user is added).
* No HTTPS termination bundled; set `COOKIE_SECURE=true` behind an HTTPS proxy.
* No general API rate limiting or audit log yet (login lockout only).
