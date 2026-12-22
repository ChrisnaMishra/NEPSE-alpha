"""Multi-symbol, long-only portfolio backtest with shared cash.

Per symbol, the strategy target on its bar t (data <= t) executes at that symbol's next bar
OPEN +/- slippage. Exits are processed before entries each day so freed cash can be reused.
Sizing:
* equal : each new position gets min(cash, equity / max_positions)
* risk  : fixed-fractional, risk `risk_fraction` of equity between entry and an ATR stop
          (entry - atr_mult * ATR14 of the decision bar), capped at max_position_fraction.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
import pandas as pd

from app.core.fees import FeeModel, FlatBpsFeeModel
from app.services.analytics.backtesting.engine import metrics
from app.services.analytics.backtesting.strategies import STRATEGIES
from app.services.analytics.indicators.core import atr
from app.services.risk_engine.sizing import position_size


@dataclass
class PortfolioConfig:
    initial_capital: float = 1_000_000.0
    slippage_bps: float = 5.0
    fee_model: FeeModel | None = None
    lot_size: int = 1
    sizing: str = "equal"  # equal | risk
    max_positions: int = 10
    risk_fraction: float = 0.01
    max_position_fraction: float = 0.2
    atr_mult: float = 2.0


def simulate_portfolio(frames: dict[str, pd.DataFrame], targets: dict[str, pd.Series], cfg: PortfolioConfig) -> dict:
    fees = cfg.fee_model or FlatBpsFeeModel(bps=0)
    slip = cfg.slippage_bps / 10_000
    syms = sorted(frames)
    by_date = {s: frames[s].reset_index(drop=True) for s in syms}
    pos_of = {s: {d: i for i, d in enumerate(by_date[s]["date"])} for s in syms}
    atrs = {s: atr(by_date[s], 14).to_numpy() for s in syms}
    tgts = {s: targets[s].to_numpy() for s in syms}
    dates = sorted(set().union(*[set(by_date[s]["date"]) for s in syms]))
    cash, held, last_close = cfg.initial_capital, {}, {}
    equity_curve, trades, total_fees, counts = [], [], 0.0, []
    equity_prev = cfg.initial_capital

    for d in dates:
        today = [s for s in syms if d in pos_of[s] and pos_of[s][d] > 0]
        # exits first
        for s in today:
            i = pos_of[s][d]
            if s in held and tgts[s][i - 1] == 0:
                h = held.pop(s)
                px = by_date[s]["open"].iat[i] * (1 - slip)
                f = fees.calculate("SELL", h["qty"], px).total
                cash += h["qty"] * px - f
                total_fees += f
                pnl = h["qty"] * px - f - h["cost"]
                trades.append({"symbol": s, "entry_date": h["date"], "entry_price": round(h["price"], 4), "quantity": h["qty"],
                               "exit_date": str(d), "exit_price": round(px, 4), "pnl": round(pnl, 2),
                               "return_pct": round(pnl / h["cost"] * 100, 3)})
        # entries
        for s in today:
            i = pos_of[s][d]
            if s in held or tgts[s][i - 1] != 1 or len(held) >= cfg.max_positions:
                continue
            px = by_date[s]["open"].iat[i] * (1 + slip)
            if cfg.sizing == "risk":
                a = atrs[s][i - 1]
                if not np.isfinite(a) or a <= 0:
                    continue
                q = position_size(equity_prev, cfg.risk_fraction, px, px - cfg.atr_mult * a, cfg.lot_size,
                                  cfg.max_position_fraction)["quantity"]
            else:
                budget = min(cash, equity_prev / cfg.max_positions)
                q = math.floor(budget / px / cfg.lot_size) * cfg.lot_size
            while q > 0 and q * px + fees.calculate("BUY", q, px).total > cash:
                q -= cfg.lot_size
            if q <= 0:
                continue
            f = fees.calculate("BUY", q, px).total
            cash -= q * px + f
            total_fees += f
            held[s] = {"qty": q, "price": px, "cost": q * px + f, "date": str(d)}
        for s in syms:
            if d in pos_of[s]:
                last_close[s] = by_date[s]["close"].iat[pos_of[s][d]]
        equity_prev = cash + sum(h["qty"] * last_close[s] for s, h in held.items())
        equity_curve.append(equity_prev)
        counts.append(len(held))
    open_positions = [{"symbol": s, "quantity": h["qty"], "entry_date": h["date"], "entry_price": round(h["price"], 4),
                       "mark": last_close[s], "unrealized_pnl": round(h["qty"] * last_close[s] - h["cost"], 2)}
                      for s, h in held.items()]
    eq = pd.Series(equity_curve, index=[str(d) for d in dates])
    return {"equity": eq, "trades": trades, "open_positions": open_positions, "fees": round(total_fees, 2),
            "avg_positions": round(float(np.mean(counts)), 2) if counts else 0, "max_positions_held": max(counts or [0])}


def run_portfolio_backtest(frames: dict[str, pd.DataFrame], strategy: str, params: dict | None, cfg: PortfolioConfig) -> dict:
    if strategy not in STRATEGIES:
        raise ValueError(f"Unknown strategy {strategy}; choose from {sorted(STRATEGIES)}")
    frames = {s: f.reset_index(drop=True) for s, f in frames.items() if len(f) >= 30}
    if not frames:
        raise ValueError("Need at least one symbol with 30+ bars")
    if cfg.sizing not in ("equal", "risk"):
        raise ValueError("sizing must be 'equal' or 'risk'")
    spec = STRATEGIES[strategy]
    p = {**spec["params"], **(params or {})}
    res = simulate_portfolio(frames, {s: spec["fn"](f, **p) for s, f in frames.items()}, cfg)
    bench_cfg = PortfolioConfig(**{**cfg.__dict__, "sizing": "equal", "max_positions": len(frames)})
    bench = simulate_portfolio(frames, {s: STRATEGIES["buy_and_hold"]["fn"](f) for s, f in frames.items()}, bench_cfg)
    return {
        "strategy": strategy, "params": p, "symbols": sorted(frames),
        "period": {"start": res["equity"].index[0], "end": res["equity"].index[-1]},
        "metrics": {**metrics(res["equity"], res["trades"], cfg.initial_capital),
                    "avg_positions": res["avg_positions"], "max_positions_held": res["max_positions_held"]},
        "benchmark": {"name": "equal-weight buy & hold of the same symbols (same costs)",
                      "metrics": metrics(bench["equity"], bench["trades"], cfg.initial_capital)},
        "fees_paid": res["fees"], "trades": res["trades"], "open_positions": res["open_positions"],
        "equity_curve": [{"date": d, "equity": round(v, 2)} for d, v in res["equity"].items()],
        "benchmark_curve": [{"date": d, "equity": round(v, 2)} for d, v in bench["equity"].items()],
        "assumptions": {"fill": "next bar open +/- slippage", "slippage_bps": cfg.slippage_bps, "sizing": cfg.sizing,
                        "max_positions": cfg.max_positions, "risk_fraction": cfg.risk_fraction,
                        "max_position_fraction": cfg.max_position_fraction, "lot_size": cfg.lot_size,
                        "fee_model": type(cfg.fee_model).__name__ if cfg.fee_model else "none"},
        "disclaimer": "Hypothetical backtest. Past simulated performance is not actual trading performance "
                      "and does not guarantee future results.",
    }
