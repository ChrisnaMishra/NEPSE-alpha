"""Multi-factor signal engine (Quant Researcher + Market Analyst roles).

The engine is deterministic and explainable. 'confidence' is a heuristic measure of how
many factors agree (0-100). It is NOT a probability of profit.
Fundamental score is only used when fundamentals are present; otherwise it is reported as
unavailable rather than guessed.
"""
from __future__ import annotations

from datetime import datetime, timezone

import numpy as np
import pandas as pd

from app.services.analytics.indicators.core import compute_all
from app.services.market_data.quality import assess

MIN_BARS = 60


def _clip(x: float, lo: float = -1.0, hi: float = 1.0) -> float:
    return float(max(lo, min(hi, x)))


def _num(x) -> float | None:
    return None if x is None or (isinstance(x, float) and np.isnan(x)) else round(float(x), 4)


def score_trend(row: pd.Series) -> tuple[float, list[str]]:
    ev, s = [], 0.0
    c = row["close"]
    for col, w in (("sma20", 0.3), ("sma50", 0.35), ("sma200", 0.35)):
        if pd.notna(row.get(col)):
            above = c > row[col]
            s += w if above else -w
            ev.append(f"Close {'above' if above else 'below'} {col.upper()} ({row[col]:.2f})")
    if pd.notna(row.get("sma50")) and pd.notna(row.get("sma200")):
        ev.append("SMA50 " + ("above" if row["sma50"] > row["sma200"] else "below") + " SMA200")
    return _clip(s), ev


def score_technical(row: pd.Series) -> tuple[float, list[str]]:
    ev, s = [], 0.0
    r = row.get("rsi14")
    if pd.notna(r):
        if r < 30:
            s += 0.4; ev.append(f"RSI {r:.1f} oversold")
        elif r > 70:
            s -= 0.4; ev.append(f"RSI {r:.1f} overbought")
        elif r >= 50:
            s += 0.2; ev.append(f"RSI {r:.1f} bullish zone")
        else:
            s -= 0.2; ev.append(f"RSI {r:.1f} bearish zone")
    h = row.get("macd_hist")
    if pd.notna(h):
        s += 0.4 if h > 0 else -0.4
        ev.append(f"MACD histogram {'positive' if h > 0 else 'negative'} ({h:.3f})")
    roc = row.get("roc20")
    if pd.notna(roc):
        s += _clip(roc * 5, -0.3, 0.3)
        ev.append(f"20-day return {roc:+.1%}")
    return _clip(s), ev


def score_volume(row: pd.Series, prev_close: float) -> tuple[float, list[str]]:
    va = row.get("vol_avg20")
    if not pd.notna(va) or va <= 0:
        return 0.0, ["Volume average unavailable"]
    ratio = row["volume"] / va
    direction = 1 if row["close"] >= prev_close else -1
    s = _clip(direction * (ratio - 1) * 0.5)
    return s, [f"Volume {ratio:.2f}x 20-day average on an {'up' if direction > 0 else 'down'} day"]


def score_fundamental(fund: dict | None) -> tuple[float | None, list[str]]:
    if not fund or fund.get("pe_ratio") is None:
        return None, ["Fundamental data not available; fundamental score excluded"]
    pe, pb = fund.get("pe_ratio"), fund.get("pb_ratio")
    s, ev = 0.0, []
    if pe <= 0:
        s -= 0.5; ev.append(f"Negative earnings (P/E {pe})")
    elif pe < 15:
        s += 0.4; ev.append(f"P/E {pe} low")
    elif pe > 40:
        s -= 0.4; ev.append(f"P/E {pe} high")
    if pb is not None:
        s += 0.2 if pb < 2 else (-0.2 if pb > 6 else 0)
        ev.append(f"P/B {pb}")
    return _clip(s), ev


def regime(row: pd.Series) -> str:
    vol = row.get("vol20")
    trend_up = pd.notna(row.get("sma200")) and row["close"] > row["sma200"]
    high_vol = pd.notna(vol) and vol > 0.45
    return ("high-volatility " if high_vol else "") + ("uptrend" if trend_up else "downtrend/neutral")


def generate_signal(df: pd.DataFrame, market: str, symbol: str, name: str = "",
                    fundamentals: dict | None = None, today=None, stale_after_days: int = 5,
                    provenance: dict | None = None, ml: dict | None = None) -> dict:
    quality = assess(df, market, today=today, stale_after_days=stale_after_days, min_bars=MIN_BARS)
    base = {"symbol": symbol, "company_name": name, "market": market,
            "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "data_quality": quality, "provenance": provenance,
            "disclaimer": "Educational analysis, not investment advice. Confidence is a factor-agreement "
                          "heuristic, not a probability of profit."}
    if quality["status"] == "fail" or quality["stale"]:
        reasons = quality["issues"] + (["Data is stale"] if quality["stale"] else [])
        return {**base, "action": "NO_SIGNAL", "explanation": "Signal withheld: " + "; ".join(reasons)}

    f = compute_all(df)
    row, prev = f.iloc[-1], f.iloc[-2]
    trend, ev_t = score_trend(row)
    tech, ev_k = score_technical(row)
    vol, ev_v = score_volume(row, prev["close"])
    fund, ev_f = score_fundamental(fundamentals)

    weights = {"trend": 0.4, "technical": 0.35, "volume": 0.1, "fundamental": 0.15}
    parts = {"trend": trend, "technical": tech, "volume": vol}
    if fund is not None:
        parts["fundamental"] = fund
    wsum = sum(weights[k] for k in parts)
    composite = sum(weights[k] * v for k, v in parts.items()) / wsum

    action = "BUY" if composite >= 0.35 else "SELL" if composite <= -0.35 else "HOLD"
    signs = [np.sign(v) for v in parts.values() if v != 0]
    agreement = abs(sum(signs)) / len(signs) if signs else 0
    confidence = round(100 * min(1.0, 0.5 * abs(composite) / 0.6 + 0.5 * agreement), 1)
    if quality["status"] == "warn":
        confidence = round(confidence * 0.8, 1)
    confidence_source = "factor_agreement"
    ml_ok = bool(ml and ml.get("status") == "approved")
    if ml_ok and action in ("BUY", "SELL"):
        p = ml["p_up"] if action == "BUY" else 1 - ml["p_up"]
        confidence, confidence_source = round(100 * p, 1), "ml_calibrated_probability"

    close = float(row["close"])
    a = float(row["atr14"]) if pd.notna(row["atr14"]) else close * 0.02
    if action == "SELL":
        entry_zone = [round(close, 2), round(close + 0.5 * a, 2)]
        stop, t1, t2 = close + 2 * a, close - 2 * a, close - 4 * a
        invalid = [f"Daily close above stop {stop:.2f}", "Close back above SMA50" if pd.notna(row["sma50"]) else "Trend reversal",
                   "RSI rises above 60 with positive MACD histogram"]
    else:
        entry_zone = [round(close - 0.5 * a, 2), round(close, 2)]
        stop, t1, t2 = close - 2 * a, close + 2 * a, close + 4 * a
        invalid = [f"Daily close below stop {stop:.2f}", "Close below SMA50" if pd.notna(row["sma50"]) else "Trend reversal",
                   "MACD histogram turns negative with volume above average"]
    rr = round(abs(t1 - close) / abs(close - stop), 2)

    def to100(x):
        return None if x is None else round((x + 1) * 50, 1)

    explanation = (f"{action}: composite score {composite:+.2f} in a {regime(row)} regime. "
                   f"Trend {trend:+.2f}, technical {tech:+.2f}, volume {vol:+.2f}"
                   + (f", fundamental {fund:+.2f}." if fund is not None else ". Fundamentals unavailable."))
    return {**base, "action": action, "as_of": str(row["date"]),
            "entry_zone": entry_zone, "stop_loss": round(stop, 2), "target_1": round(t1, 2),
            "target_2": round(t2, 2), "risk_reward": rr,
            "scores": {"technical": to100(tech), "trend": to100(trend), "volume": to100(vol),
                       "fundamental": to100(fund), "composite": round(composite, 3)},
            "model_confidence": confidence, "confidence_source": confidence_source, "regime": regime(row),
            "evidence": {"trend": ev_t, "technical": ev_k, "volume": ev_v, "fundamental": ev_f},
            "indicators": {k: _num(row.get(k)) for k in
                           ["close", "sma20", "sma50", "sma200", "rsi14", "macd", "macd_signal",
                            "macd_hist", "atr14", "vol20", "roc20", "roc60"]},
            "explanation": explanation, "invalidation": invalid,
            "ml_model": ml if ml_ok else {"status": (ml or {}).get("status", "none"),
                                          "note": "No approved ML model for this market; confidence is the factor-agreement heuristic."}}
