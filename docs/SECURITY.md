# Security

* Secrets live only in `.env` (git-ignored). `.env.example` holds placeholders.
* **Authentication:** every API route except `/api/health*` and `/api/auth/*` needs a session.
  * Passwords: scrypt (N=2^14, r=8, p=1, 16-byte salt), minimum 10 characters, set via
    `scripts/create_user.py` (never passed on the command line), or once on the login page, only from the computer running the app and only while no user exists.
  * Sessions: random 256-bit token in an `HttpOnly`, `SameSite=Strict` cookie (`Secure` when
    `COOKIE_SECURE=true`); only its SHA-256 hash is stored; expires after `SESSION_HOURS`.
  * CSRF: writes also require the `X-Requested-With: hub` header (blocked cross-site by CORS).
  * Brute force: 5 failed logins lock the account for 5 minutes; same error for unknown user
    and wrong password.
* **Owner and users:** the first login is the owner (`admin`). Only the owner can add users, block them, set a new
  password, and change shared data (prices, calendars, models). Blocking or a new password signs the user out at once.
* **Open sign-up** (`ALLOW_SIGNUP=true`, off by default) gives each person a private `member` account. See `SIGN_UP.md`.
* **Recovery code:** shown once, about 98 random bits, only its SHA-256 hash is stored, replaced after each use.
* Passwords can never be read back, by anyone. The Show button only reveals what is being typed.
* **Brokers:** the app only links to `tmsNN.nepsetms.com.np` or the broker's own system listed in
  `backend/app/core/brokers.py`. It must never ask for, receive or store TMS or MeroShare logins.
* No real-money execution path exists; `REAL_TRADING_ENABLED = False` is a constant, not config.
* Input validation: Pydantic models with bounds; symbol regex `^[A-Za-z0-9\-\.&_]{1,32}$`;
  CSV uploads capped at 10 MB and parsed as data only.
* SQL access goes through SQLAlchemy (parameterised).
* CORS limited to the configured dev origins; methods GET/POST/PATCH/DELETE.
* Docker binds ports to `127.0.0.1` only. Containers run as non-root.
* Dependency checks: `pip-audit -r backend/requirements.txt` and `npm audit` (both run in CI).

## Data ownership and remaining deployment controls

Personal data now carries an owner foreign key: holdings, watchlist items, paper accounts and alert rules. Portfolio, watchlist, paper-account/order, alert-event and CSV-export routes filter by the authenticated owner; child paper positions and orders are reachable only through an owned paper account. Alert evaluation is scoped to the owner as well. Market instruments, price bars and recorded signal history remain shared market data, not private portfolio records.

Alembic migration 0005 creates the auth tables where absent, adds owner keys, and assigns legacy personal rows only when exactly one existing user can be identified. It deliberately aborts when existing personal data cannot be attributed safely; back up the database and resolve ownership before retrying. Cross-user authorization tests cover paper accounts, holdings, watchlists and alert rules.

**Do not expose the app publicly until the latest CI run passes and a deployment-specific migration/backup has been rehearsed.**
* No role-based authorization yet; global reference-data administration is not separated from ordinary authenticated users.
* No HTTPS termination bundled; set `COOKIE_SECURE=true` behind an HTTPS proxy.
* API rate limits exist only in demo and open sign-up mode, in memory for one process. No audit log yet.
