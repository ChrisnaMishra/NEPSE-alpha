import runpy
from pathlib import Path

from app.database.session import SessionLocal
from app.models import AuthSession, User, WatchlistItem

SCRIPT = str(Path(__file__).absolute().parents[2] / "scripts" / "seed_demo.py")


def test_seed_demo_gives_the_watchlist_to_the_login_and_can_be_repeated(client):
    main = runpy.run_path(SCRIPT)["main"]
    main()
    main()
    assert [w["symbol"] for w in client.get("/api/watchlist").json()] == ["DEMO-NPBANK", "DEMO-INIT", "DEMO-USTECH"]


def test_seed_demo_works_before_a_login_exists(anon_client, capsys):
    db = SessionLocal()
    db.query(AuthSession).delete()
    db.query(User).delete()
    db.commit()
    runpy.run_path(SCRIPT)["main"]()
    assert db.query(WatchlistItem).count() == 0
    db.close()
    assert "No login yet" in capsys.readouterr().out
