# API documentation

Interactive OpenAPI docs: http://127.0.0.1:8000/docs (generated from the code, always current).
All routes are under `/api`. Market codes: `NP`, `IN`, `US`.

| Method | Path | Purpose |
|---|---|---|
| GET | `/health` | Liveness; also reports `real_trading_enabled: false` |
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
| GET/POST | `/paper/accounts` | List / create paper accounts |
| GET | `/paper/accounts/{id}` | Account summary |
| GET/POST | `/paper/accounts/{id}/orders` | Order history / place a paper order |
| GET | `/portfolio` | Holdings valuation, exposure, risk |
| POST / DELETE | `/portfolio/holdings`, `/portfolio/holdings/{id}` | Manage holdings |
| GET / POST / DELETE | `/watchlist`, `/watchlist/{id}` | Manage watchlist |
| POST | `/assistant/ask` | Local assistant (stored data only) |

Example:
```powershell
Invoke-RestMethod -Method Post http://127.0.0.1:8000/api/backtest -ContentType application/json `
  -Body '{"market":"US","symbol":"DEMO-USTECH","strategy":"sma_crossover","initial_capital":100000}'
```
Errors return `{"detail": "..."}` with 404 (unknown symbol), 409 (duplicate), 413 (upload too large),
422 (validation / order rejected).
