"""Event-driven, long-only backtester.

Timing (prevents look-ahead): the strategy's target on bar t (computed from bars <= t) is
executed at the OPEN of bar t+1, adjusted by slippage. Equity is marked at each close.
Results are hypothetical and are labelled as such in every response.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
import pandas as pd

from app.core.fees import FeeModel, FlatBpsFeeModel
from app.services.analytics.backtesting.strategies import STRATEGIES, buy_and_hold

TRADING_DAYS = 252


@dataclass
class BacktestConfig:
    initial_capital: float = 100_000.0
    slippage_bps: float = 5.0
    fee_model: FeeModel | None = None
    lot_size: int = 1


def _buy_qty(cash: float, price: float, fees: FeeModel, lot: int) -> int:
    qty = math.floor(cash / price / lot) * lot
    while qty > 0 and qty * price + fees.calculate("BUY", qty, price).total > cash:
        qty -= lot
    return max(qty, 0)


def simulate(df: pd.DataFrame, target: pd.Series, cfg: BacktestConfig) -> dict:
    fees = cfg.fee_model or FlatBpsFeeModel(bps=0)
    slip = cfg.slippage_bps / 10_000
    cash, qty, cost_basis = cfg.initial_capital, 0, 0.0
    equity, trades, total_fees = [], [], 0.0
    entry = None
    opens, closes = df["open"].to_numpy(float), df["close"].to_numpy(float)
    tgt = target.to_numpy()
    for i in range(len(df)):
        if i > 0:
            want = tgt[i - 1]
            if want == 1 and qty == 0:
                px = opens[i] * (1 + slip)
                q = _buy_qty(cash, px, fees, cfg.lot_size)
                if q > 0:
                    f = fees.calculate("BUY", q, px).total
                    cash -= q * px + f
                    total_fees += f
                    qty, cost_basis = q, q * px + f
                    entry = {"entry_date": str(df["date"].iloc[i]), "entry_price": round(px, 4), "quantity": q}
            elif want == 0 and qty > 0:
                px = opens[i] * (1 - slip)
                f = fees.calculate("SELL", qty, px).total
                proceeds = qty * px - f
                cash += proceeds
                total_fees += f
                pnl = proceeds - cost_basis
                trades.append({**entry, "exit_date": str(df["date"].iloc[i]), "exit_price": round(px, 4),
                               "pnl": round(pnl, 2), "return_pct": round(pnl / cost_basis * 100, 3)})
                qty, cost_basis, entry = 0, 0.0, None
        equity.append(cash + qty * closes[i])
    open_trade = None
    if qty > 0:
        open_trade = {**entry, "mark_price": closes[-1],
                      "unrealized_pnl": round(qty * closes[-1] - cost_basis, 2)}
    eq = pd.Series(equity, index=df["date"].astype(str))
    return {"equity": eq, "trades": trades, "open_trade": open_trade, "fees": round(total_fees, 2)}


def metrics(eq: pd.Series, trades: list[dict], initial: float) -> dict:
    rets = eq.pct_change().dropna()
    n = len(eq)
    total = eq.iloc[-1] / initial - 1
    ann = (eq.iloc[-1] / initial) ** (TRADING_DAYS / max(n - 1, 1)) - 1 if eq.iloc[-1] > 0 else -1.0
    std = rets.std(ddof=1)
    sharpe = float(rets.mean() / std * np.sqrt(TRADING_DAYS)) if std and std > 0 else None
    downside = np.sqrt((np.minimum(rets, 0) ** 2).mean())
    sortino = float(rets.mean() / downside * np.sqrt(TRADING_DAYS)) if downside > 0 else None
    peak = eq.cummax()
    mdd = float(((eq - peak) / peak).min())
    pnls = [t["pnl"] for t in trades]
    wins = [p for p in pnls if p > 0]
    losses = [p for p in pnls if p <= 0]
    gross_loss = -sum(losses)
    return {
        "total_return": round(total, 6), "annualized_return": round(ann, 6),
        "max_drawdown": round(mdd, 6),
        "sharpe_ratio": None if sharpe is None else round(sharpe, 4),
        "sortino_ratio": None if sortino is None else round(sortino, 4),
        "win_rate": round(len(wins) / len(pnls), 4) if pnls else None,
        "profit_factor": round(sum(wins) / gross_loss, 4) if gross_loss > 0 else None,
        "num_trades": len(pnls),
        "avg_trade_pnl": round(float(np.mean(pnls)), 2) if pnls else None,
        "final_equity": round(float(eq.iloc[-1]), 2),
    }


def run_backtest(df: pd.DataFrame, strategy: str, params: dict | None, cfg: BacktestConfig) -> dict:
    if strategy not in STRATEGIES:
        raise ValueError(f"Unknown strategy {strategy}; choose from {sorted(STRATEGIES)}")
    if len(df) < 30:
        raise ValueError("At least 30 bars are required for a backtest")
    df = df.reset_index(drop=True)
    spec = STRATEGIES[strategy]
    p = {**spec["params"], **(params or {})}
    target = spec["fn"](df, **p)
    res = simulate(df, target, cfg)
    bench = simulate(df, buy_and_hold(df), cfg)
    return {
        "strategy": strategy, "params": p, "bars": len(df),
        "period": {"start": str(df["date"].iloc[0]), "end": str(df["date"].iloc[-1])},
        "metrics": metrics(res["equity"], res["trades"], cfg.initial_capital),
        "benchmark": {"name": "buy_and_hold (same costs)",
                      "metrics": metrics(bench["equity"], bench["trades"], cfg.initial_capital)},
        "fees_paid": res["fees"], "trades": res["trades"], "open_trade": res["open_trade"],
        "equity_curve": [{"date": d, "equity": round(v, 2)} for d, v in res["equity"].items()],
        "benchmark_curve": [{"date": d, "equity": round(v, 2)} for d, v in bench["equity"].items()],
        "assumptions": {"fill": "next bar open +/- slippage", "slippage_bps": cfg.slippage_bps,
                        "fee_model": type(cfg.fee_model).__name__ if cfg.fee_model else "none",
                        "lot_size": cfg.lot_size, "position": "long-only, all-in"},
        "disclaimer": "Hypothetical backtest. Past simulated performance is not actual trading performance "
                      "and does not guarantee future results.",
    }
