# Public view-only demo

A version of NEPSE Alpha that anyone can open without signing in. It uses made-up `DEMO-*` stocks,
not real NEPSE data.

## What is different from the normal app
| | Normal | Demo (`DEMO_MODE=true`) |
|---|---|---|
| Sign-in | Required | None; everyone shares one built-in user |
| Data | Your database | A new throwaway database with simulated stocks; `DATABASE_URL` is ignored |
| Changing data | Yes | Refused by the API and hidden in the dashboard |
| Backtests, scanner, assistant | Yes | Yes, with a limit per minute |

The rules are in `backend/app/demo.py`. New routes that write are refused by default. Prices are refreshed
once a day so the examples stay recent. Run a single worker: the database and limits are kept in the process.

## Try it on your computer
```powershell
cd apps\web; npm ci; npm run build
cd ..\..\backend
$env:DEMO_MODE = "true"; $env:STATIC_DIR = "../apps/web/dist"
uvicorn app.main:app --port 8001
```
Open http://127.0.0.1:8001. Close that terminal afterwards so the settings do not carry over.
With Docker, use the commands at the top of `infrastructure/demo.Dockerfile`.

## Put it online with Render
`render.yaml` describes the service.
1. Sign in at https://render.com with GitHub and allow access to this repository only.
2. Choose **New → Blueprint**, pick this repository, check that the plan is **Free**, and apply.
3. Open the `onrender.com` address it gives you.

The [free plan](https://render.com/docs/free) sleeps after 15 minutes without visitors, and the next visit then
takes about a minute. The demo loses nothing when that happens, because its data is recreated at every start.

## Before a full public version
The demo does not make the normal app ready for public accounts. That still needs sign-up, separate admin
rights for shared prices, backups, a permitted price source, and advice on Nepal's rules for publishing signals.
