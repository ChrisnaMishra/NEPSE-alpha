from datetime import date, timedelta

import pandas as pd
import pytest

from app.services.analytics.backtesting.portfolio import PortfolioConfig, run_portfolio_backtest, simulate_portfolio
from app.services.market_data.simulator import generate
from tests.test_api import upload


def frame(opens, closes):
    d0 = date(2024, 1, 1)
    return pd.DataFrame({"date": [d0 + timedelta(days=i) for i in range(len(opens))], "open": opens,
                         "high": [max(o, c) for o, c in zip(opens, closes, strict=True)],
                         "low": [min(o, c) for o, c in zip(opens, closes, strict=True)], "close": closes, "volume": 1})


def test_equal_weight_hand_example():
    # Both bought at bar1 open 10 with 50 each -> 5 shares each. A closes 20 on bar3 -> equity 5*20 + 5*10 = 150.
    frames = {"A": frame([10, 10, 10, 10], [10, 10, 10, 20]), "B": frame([10] * 4, [10] * 4)}
    targets = {s: pd.Series([1, 1, 1, 1]) for s in frames}
    res = simulate_portfolio(frames, targets, PortfolioConfig(initial_capital=100, slippage_bps=0, max_positions=2))
    assert res["equity"].tolist() == [100, 100, 100, 150]
    assert res["max_positions_held"] == 2


def test_exit_frees_cash_for_entry_same_day():
    # A held from bar1, exit signal on bar1 -> sold at bar2 open (cash 120); B entry signal on bar1 -> bought at bar2.
    # Sizing uses equity at the previous close (100 / 1 position = 100 -> 10 shares), not the 120 known only intraday.
    frames = {"A": frame([10, 10, 12, 12], [10, 10, 12, 12]), "B": frame([10, 10, 10, 10], [10, 10, 10, 10])}
    targets = {"A": pd.Series([1, 0, 0, 0]), "B": pd.Series([0, 1, 1, 1])}
    res = simulate_portfolio(frames, targets, PortfolioConfig(initial_capital=100, slippage_bps=0, max_positions=1))
    assert [t["symbol"] for t in res["trades"]] == ["A"] and res["trades"][0]["pnl"] == 20
    assert res["open_positions"][0]["symbol"] == "B" and res["open_positions"][0]["quantity"] == 10


def test_risk_sizing_uses_atr_stop():
    f = generate("US", "R", days=120, seed=2).bars
    res = simulate_portfolio({"R": f}, {"R": pd.Series([1] * len(f))},
                             PortfolioConfig(initial_capital=100_000, slippage_bps=0, sizing="risk", risk_fraction=0.01,
                                             max_position_fraction=1.0))
    # No ATR for the first 14 bars, so the first entry happens once ATR exists; risk <= 1% of equity
    assert res["open_positions"]
    pos = res["open_positions"][0]
    from app.services.analytics.indicators.core import atr
    i = list(f["date"].astype(str)).index(pos["entry_date"])
    a = atr(f, 14).iloc[i - 1]
    assert pos["quantity"] * 2 * a <= 1000 + 1e-6


def test_portfolio_no_lookahead():
    frames = {s: generate("US", s, days=200, seed=k).bars for k, s in enumerate(["X", "Y", "Z"])}
    a = run_portfolio_backtest(frames, "sma_crossover", None, PortfolioConfig())
    changed = {s: f.copy() for s, f in frames.items()}
    for f in changed.values():
        f.loc[150:, ["open", "high", "low", "close"]] *= 2
    b = run_portfolio_backtest(changed, "sma_crossover", None, PortfolioConfig())
    assert a["equity_curve"][:150] == b["equity_curve"][:150]


def test_portfolio_endpoint(client):
    for s in ("P1", "P2", "P3"):
        upload(client, market="NP", symbol=s)
    r = client.post("/api/backtest/portfolio", json={"market": "NP", "strategy": "sma_crossover", "sizing": "risk",
                                                     "max_positions": 2})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["symbols"] == ["P1", "P2", "P3"] and body["metrics"]["max_positions_held"] <= 2
    assert body["assumptions"]["lot_size"] == 10 and "Hypothetical" in body["disclaimer"]
    assert client.post("/api/backtest/portfolio", json={"market": "NP", "symbols": ["NOPE"], "strategy": "sma_crossover"}).status_code == 404
    with pytest.raises(AssertionError):
        assert client.post("/api/backtest/portfolio", json={"market": "NP", "strategy": "x"}).status_code == 200
