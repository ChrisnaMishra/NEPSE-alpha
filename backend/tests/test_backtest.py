from datetime import date, timedelta

import numpy as np
import pandas as pd
import pytest

from app.core.fees import FlatBpsFeeModel
from app.services.analytics.backtesting.engine import BacktestConfig, metrics, run_backtest, simulate
from app.services.market_data.simulator import generate


def bars(opens, closes):
    d0 = date(2024, 1, 1)
    return pd.DataFrame({"date": [d0 + timedelta(days=i) for i in range(len(opens))], "open": opens,
                         "high": np.maximum(opens, closes), "low": np.minimum(opens, closes),
                         "close": closes, "volume": 1000})


def test_hand_example_next_bar_fill():
    # target on bar0=1 -> buy at bar1 open 10: 10 shares. target bar2=0 -> sell at bar3 open 12.
    df = bars([10, 10, 12, 12], [10, 11, 12, 13])
    res = simulate(df, pd.Series([1, 1, 0, 0]), BacktestConfig(initial_capital=100, slippage_bps=0))
    assert res["equity"].tolist() == [100, 110, 120, 120]
    assert len(res["trades"]) == 1 and res["trades"][0]["pnl"] == 20
    m = metrics(res["equity"], res["trades"], 100)
    assert m["total_return"] == pytest.approx(0.2)
    assert m["max_drawdown"] == 0
    assert m["win_rate"] == 1.0
    r = pd.Series([100, 110, 120, 120]).pct_change().dropna()
    assert m["sharpe_ratio"] == pytest.approx(r.mean() / r.std(ddof=1) * np.sqrt(252), rel=1e-3)


def test_costs_and_slippage_reduce_return():
    df = bars([10, 10, 12, 12], [10, 11, 12, 13])
    cfg = BacktestConfig(initial_capital=1000, slippage_bps=100, fee_model=FlatBpsFeeModel(bps=50))
    res = simulate(df, pd.Series([1, 1, 0, 0]), cfg)
    t = res["trades"][0]
    assert t["entry_price"] == pytest.approx(10.1)    # 1% slippage up
    assert t["exit_price"] == pytest.approx(11.88)    # 1% slippage down
    assert res["equity"].iloc[-1] < 1200


def test_no_lookahead_future_change_does_not_alter_past():
    s = generate("US", "DEMO-T", days=300, seed=3).bars
    a = run_backtest(s, "sma_crossover", None, BacktestConfig())
    s2 = s.copy()
    s2.loc[250:, ["open", "high", "low", "close"]] *= 3
    b = run_backtest(s2, "sma_crossover", None, BacktestConfig())
    assert a["equity_curve"][:250] == b["equity_curve"][:250]


def test_report_contains_required_fields():
    s = generate("NP", "DEMO-T", days=300, seed=5).bars
    r = run_backtest(s, "rsi_reversion", None, BacktestConfig(lot_size=10))
    for k in ["total_return", "annualized_return", "max_drawdown", "sharpe_ratio", "sortino_ratio",
              "win_rate", "profit_factor", "num_trades", "avg_trade_pnl"]:
        assert k in r["metrics"]
    assert "Hypothetical" in r["disclaimer"]
    assert r["benchmark"]["metrics"]["num_trades"] == 0  # buy & hold never closes


def test_unknown_strategy():
    with pytest.raises(ValueError):
        run_backtest(generate("US", "X", 100).bars, "nope", None, BacktestConfig())
