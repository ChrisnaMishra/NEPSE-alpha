# API documentation

Interactive OpenAPI docs: http://127.0.0.1:8000/docs (generated from the code, always current).
All routes are under `/api`. Market codes: `NP`, `IN`, `US`.

**Auth:** everything except `/health`, `/health/ready` and `/auth/*` needs the session cookie from
`POST /auth/login`. Every non-GET request must send `X-Requested-With: hub`.

| Method | Path | Purpose |
|---|---|---|
| GET | `/health` | Liveness; also reports `real_trading_enabled: false` |
| GET | `/auth/status` | `{authenticated, username, user_exists}` |
| POST | `/auth/login` `{username,password}` | Sets session cookie; 401 bad credentials, 429 locked |
| POST | `/auth/logout` | Ends the session |
| GET | `/health/ready` | DB connectivity + provider status |
| GET | `/markets` | Session status per market, index snapshots (or `no_data`) |
| GET | `/providers` | Data provider configuration |
| GET | `/instruments?market=` | Instruments list |
| GET | `/prices/{market}/{symbol}?limit=` | OHLCV bars with provenance |
| GET | `/data-quality/{market}/{symbol}` | Quality report |
| POST | `/import/csv` (multipart: market, symbol, name, sector, is_index, file) | Import/upsert bars |
| POST | `/scanner` | Screen with filters (JSON body; see `ScanRequest`) |
| GET | `/signals?market=` | Signals for all instruments |
| GET | `/signals/{market}/{symbol}` | Full signal with evidence |
| GET | `/analysts/{market}/{symbol}` | 7-role analyst workflow |
| GET | `/backtest/strategies` | Available strategies and default params |
| POST | `/backtest` | Run a backtest |
| POST | `/backtest/portfolio` | Multi-stock backtest: `market`, `symbols` (empty = all), `strategy`, `sizing` equal/risk, `max_positions`, `risk_fraction`, `max_position_fraction` |
| POST | `/ml/train` | Train + walk-forward evaluate + gate: `market`, `horizon` (default 5), `model_type` auto/logistic/gradient_boosting/xgboost |
| GET | `/ml/models?market=` | Model list with status and out-of-sample metrics |
| GET | `/ml/models/{id}` | Full evaluation report (folds, calibration, baselines, gate reasons) |
| POST | `/ml/models/{id}/retire` | Stop serving a model |
| POST | `/history/record` | Save today's signal per stock (`market`, `symbols` optional). Same day = update. |
| POST | `/history/backfill` | Reconstruct past signals from data up to each date (`market`, `symbols` ≤ 20, `bars` ≤ 750). Rules only; never overwrites recorded ones. |
| GET | `/history/signals?market=&symbol=&source=` | Records with outcomes (`ret_5`, `ret_20`, `first_hit`, `correct`, `status`) and a summary |
| GET | `/brokers` | NEPSE brokers and their TMS address (`null` if none was found). Needs no login |
| GET/PATCH | `/me/settings` | Own broker, notification choices, quiet hours, email |
| GET/POST | `/admin/users` | Owner: list / add logins |
| PATCH | `/admin/users/{id}` `{active}` | Owner: allow or block a login |
| POST | `/admin/users/{id}/password` | Owner: set a new password |
| GET | `/alerts/kinds` | Available alert conditions |
| GET/POST | `/alerts/rules` | List / create (`market`, `symbol`, `kind`, `threshold`, `note`) |
| PATCH/DELETE | `/alerts/rules/{id}` | Pause/resume (`active`) / delete |
| GET | `/alerts/events?unread_only=` | Triggered alerts and unread count |
| POST | `/alerts/events/read`, `/alerts/evaluate` | Mark all read / check all rules now |
| GET | `/reports/daily/{market}` and `/reports/daily/{market}.html` | Daily report as JSON / printable page |
| GET | `/export/signal-history.csv`, `/export/alerts.csv`, `/export/holdings.csv`, `/export/paper-orders.csv?account_id=` | CSV downloads |

Import endpoints (`/import/csv`, `/import/bulk`, `/providers/alpha-vantage/refresh`) now also return
`alerts: {rules_checked, events_created}`.
| GET/POST | `/paper/accounts` | List / create paper accounts |
| GET | `/paper/accounts/{id}` | Account summary |
| GET/POST | `/paper/accounts/{id}/orders` | Order history / place a paper order |
| GET | `/companies` | Every NEPSE-listed company and mutual fund: symbol, name, sector, `has_prices`, `watched`. No prices |
| POST | `/auth/signup` | Open sign-up mode only: `username`, `password`; returns the one-time `recovery_code` |
| POST | `/auth/recover` | New password with `username`, `recovery_code`, `new_password`; returns a new code |
| POST | `/auth/recovery-code`, `/auth/delete-account` | Need `current_password`; make a new code, or delete own account |
| GET | `/portfolio` | Holdings valuation, exposure, risk |
| POST | `/portfolio/import/preview` | Read NEPSE holdings from MeroShare/TMS `tables` (text) and compare with saved ones; saves nothing |
| POST | `/portfolio/import` | Save checked `rows` (`symbol`, `quantity`, `avg_price`); replaces listed shares, keeps the rest |
| POST / DELETE | `/portfolio/holdings`, `/portfolio/holdings/{id}` | Manage holdings |
| GET / POST / DELETE | `/watchlist`, `/watchlist/{id}` | Manage watchlist |
| POST | `/assistant/ask` | Local assistant (stored data only) |
| POST | `/import/bulk` (multipart: market, layout, file) | Multi-symbol import (`auto`, `generic`, `nse_udiff`, `nse_legacy`, `nepse_price`) |
| POST | `/import/fundamentals` (multipart: market, source, file) | Update P/E, P/B, market cap, sector |
| GET / POST / DELETE | `/holidays/{market}`, `/holidays/{market}/import`, `/holidays/{market}/{id}` | Holiday calendar |
| GET | `/corporate-actions/{market}/{symbol}` | Recorded splits/bonuses |
| POST / DELETE | `/corporate-actions`, `/corporate-actions/{id}` | Add (`value`: split ratio or bonus %) / remove |
| POST | `/providers/alpha-vantage/refresh` `{symbols:[...]}` | US EOD refresh (needs key, max 25) |

Example:
```powershell
$h = @{ 'X-Requested-With' = 'hub' }
$cred = @{ username = 'yourname'; password = (Read-Host 'Password') } | ConvertTo-Json
Invoke-RestMethod -Method Post http://127.0.0.1:8000/api/auth/login -Headers $h -ContentType application/json -Body $cred -SessionVariable s
Invoke-RestMethod -Method Post http://127.0.0.1:8000/api/backtest -WebSession $s -Headers $h -ContentType application/json `
  -Body '{"market":"US","symbol":"DEMO-USTECH","strategy":"sma_crossover","initial_capital":100000}'
```
Errors return `{"detail": "..."}` with 404 (unknown symbol), 409 (duplicate), 413 (upload too large),
422 (validation / order rejected).
