"""Create the login user (run once). The password is typed interactively and never echoed.

Usage (from the backend folder, venv active):  python ../scripts/create_user.py <username>
"""
from __future__ import annotations

import getpass
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).absolute().parents[1] / "backend"))

import app.models  # noqa: E402,F401
from app.core.security import create_user  # noqa: E402
from app.database.session import Base, SessionLocal, engine  # noqa: E402


def main() -> int:
    if len(sys.argv) != 2:
        print(__doc__)
        return 2
    Base.metadata.create_all(engine)
    pw = getpass.getpass("Password (min 10 chars): ")
    if pw != getpass.getpass("Repeat password: "):
        print("Passwords do not match.")
        return 1
    db = SessionLocal()
    try:
        create_user(db, sys.argv[1], pw)
    except ValueError as exc:
        print(f"Error: {exc}")
        return 1
    finally:
        db.close()
    print(f"User '{sys.argv[1]}' created.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
