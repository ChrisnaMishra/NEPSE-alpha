# Open sign-up

With `ALLOW_SIGNUP=true` anyone who can open the site can create a private account. It is off by default.

* The owner's login must exist first. Create it on the server with `scripts/create_user.py`.
* Everyone who signs up is an ordinary user: they see only their own shares, watchlist, alerts and practice trades.
* No email is needed. Each person gets a recovery code once, and can delete their account in Settings.
* **Practice prices only.** Showing real NEPSE prices or signals to the public needs permission. In this mode
  the server won't start on a database with real prices, and refuses every price import, for the owner too.
* Limits per visitor: 5 new accounts an hour, 10 password attempts a minute, 240 requests a minute.

## Before opening it to the public

* A permanent database with automatic, tested backups. The free demo host loses its files on restart.
* HTTPS with `COOKIE_SECURE=true`, and one process only (`--workers 1`), because the limits are kept in memory.
* `--proxy-headers` with the host's own proxy trusted, so limits count visitors and not the proxy.
* A privacy notice, and advice from SEBON or a lawyer about what may be offered.
* Limits on how much each account can save.
