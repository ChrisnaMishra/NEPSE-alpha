# Contributing

1. Branch from `main`: `git switch -c feature/<name>`.
2. Keep routers thin; put logic in `backend/app/services/`.
3. Every financial calculation needs a test with a hand-computed expected value
   (show the arithmetic in a comment, like `tests/test_indicators.py`).
4. Never add look-ahead: features may use bars `<= t` only; fills happen at `t+1`.
5. Never display a price without its `data_status` and source.
6. Run before pushing:
   ```powershell
   cd backend; ruff check app tests; pytest -q
   cd ..\frontend; npx tsc -b; npx vitest run
   ```
7. New dependency? Record licence, maintenance status and Python-version support in the PR.
8. Database change? Add an Alembic migration: `alembic revision --autogenerate -m "<msg>"`.
