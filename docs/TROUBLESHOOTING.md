# Troubleshooting

| Symptom | Fix |
|---|---|
| Login page says no user exists | Open the app on the computer that runs it and create the login on the page, or run: `cd backend; python ..\scripts\create_user.py yourname` |
| "Too many failed attempts" | Wait 5 minutes (lockout after 5 wrong passwords). |
| Forgot password | Stop the app, delete the user row (or the DB in dev) and run `create_user.py` again. |
| API returns 403 "Missing CSRF header" | Call the API with header `X-Requested-With: hub` (the dashboard does this). |
| Bulk import "Unrecognised CSV layout" | Rename columns to `symbol,date,open,high,low,close,volume` and use *Generic*. |
| `venv`/`pip` fails with `WinError 206 filename too long` | Move the project to a short path (e.g. `C:\dev\NEPSE-alpha`) or enable Win32 long paths. |
| `ModuleNotFoundError` for a file that exists (Windows) | Same path-length cause. |
| Dashboard shows "API: unreachable" / 502 in console | Start the backend on port 8000; the Vite proxy forwards `/api`. Set `VITE_API_TARGET` if you use another port. |
| Signals say `NO_SIGNAL ... stale` | Latest bar is older than `STALE_AFTER_DAYS`. Import newer data. |
| Paper order "price is N days old" | Same as above, by design. |
| Index cards show "no data source" | Import index CSV on Markets with the *Index* option. |
| CSV import 422 "missing required columns" | Header must include date, open, high, low, close. |
| Alpha Vantage "returned no data: ..." | Free quota exceeded or bad key; message is passed through. |
| `alembic upgrade` can't open DB | Use a Windows-style path in `DATABASE_URL` (`sqlite:///C:/...`). |
