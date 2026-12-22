"""Seven-role analyst workflow. Each analyst is deterministic and cites its evidence.
The Final Decision Analyst re-checks key conditions itself instead of averaging votes."""
from __future__ import annotations

import pandas as pd

from app.services.analytics.indicators.core import compute_all
from app.services.analytics.signals.engine import generate_signal
from app.services.risk_engine.sizing import historical_var, max_drawdown, position_size


def _report(role, findings, evidence, risks, limitations, rec):
    return {"role": role, "findings": findings, "evidence": evidence, "risks": risks,
            "data_limitations": limitations, "recommendation": rec}


def run_team(df: pd.DataFrame, market: str, symbol: str, name: str = "", fundamentals: dict | None = None,
             benchmark: pd.DataFrame | None = None, portfolio_weight: float = 0.0,
             capital: float = 1_000_000, provenance: dict | None = None, today=None, ml: dict | None = None) -> dict:
    sig = generate_signal(df, market, symbol, name, fundamentals, provenance=provenance, today=today, ml=ml)
    base_lim = [f"Data status: {(provenance or {}).get('data_status')}"]
    if sig["action"] == "NO_SIGNAL":
        return {"symbol": symbol, "market": market, "agents": [],
                "final": _report("Final Decision Analyst", sig["explanation"], [], [], base_lim, "NO TRADE"),
                "signal": sig}
    f = compute_all(df)
    row = f.iloc[-1]
    rets = df["close"].astype(float).pct_change()
    agents = []

    # 1 Market analyst
    if benchmark is not None and len(benchmark) > 200:
        b = compute_all(benchmark).iloc[-1]
        up = b["close"] > b["sma200"]
        agents.append(_report("Market Analyst", f"Benchmark is in a {'bull' if up else 'bear'} regime",
                              [f"Benchmark close {b['close']:.2f} vs SMA200 {b['sma200']:.2f}"], [], [],
                              "SUPPORTIVE" if up else "CAUTIOUS"))
    else:
        agents.append(_report("Market Analyst", "No benchmark index data stored for this market",
                              [], ["Market direction unknown"], ["Index data not loaded"], "NEUTRAL"))
    # 2 Technical
    agents.append(_report("Technical Analyst", f"Technical score {sig['scores']['technical']}/100, trend {sig['scores']['trend']}/100",
                          sig["evidence"]["technical"] + sig["evidence"]["trend"],
                          ["Indicators lag price; whipsaws are common in ranges"], [], sig["action"]))
    # 3 Fundamental
    fs = sig["scores"]["fundamental"]
    agents.append(_report("Fundamental Analyst",
                          "No fundamentals available" if fs is None else f"Fundamental score {fs}/100",
                          sig["evidence"]["fundamental"], [],
                          ["Fundamentals must be imported or fetched"] if fs is None else [],
                          "ABSTAIN" if fs is None else ("POSITIVE" if fs > 55 else "NEGATIVE" if fs < 45 else "NEUTRAL")))
    # 4 Quant
    r = rets.dropna()
    drift = float(r.tail(250).mean() * 252) if len(r) else 0.0
    hit = float((r.tail(250) > 0).mean()) if len(r) else 0.0
    ml_ok = bool(ml and ml.get("status") == "approved")
    if ml_ok:
        p_up = ml["p_up"]
        agents.append(_report("Quantitative Analyst",
                              f"ML model #{ml['model_id']} ({ml['model_type']}): P(up in {ml['horizon']} bars) = {p_up:.0%}",
                              [f"Out-of-sample AUC {ml['oos_auc']}, Brier {ml['oos_brier']}",
                               f"Annualised drift (last 250 bars) {drift:+.1%}; up-day ratio {hit:.0%}"],
                              ["Model edge is small and can decay; probability is before costs"], [],
                              "POSITIVE" if p_up >= 0.55 else "NEGATIVE" if p_up <= 0.45 else "NEUTRAL"))
    else:
        agents.append(_report("Quantitative Analyst", f"Annualised drift (last 250 bars) {drift:+.1%}; up-day ratio {hit:.0%}",
                              [f"{len(r)} daily returns analysed"], ["Past drift does not persist reliably"],
                              ["No approved ML model for this market"],
                              "POSITIVE" if drift > 0.05 else "NEGATIVE" if drift < -0.05 else "NEUTRAL"))
    # 5 Risk
    var95 = historical_var(r.tail(250))
    mdd = max_drawdown(df["close"].astype(float).tail(250))
    size = position_size(capital, 0.01, sig["indicators"]["close"], sig["stop_loss"]) if sig["action"] == "BUY" else None
    risk_ok = sig["risk_reward"] >= 1.5 and (row["vol20"] if pd.notna(row["vol20"]) else 0) < 0.6
    agents.append(_report("Risk Manager", f"1-day 95% VaR {var95:.2%}; 1-year max drawdown {mdd:.1%}; R:R {sig['risk_reward']}",
                          [f"ATR14 {sig['indicators']['atr14']}", f"Volatility {sig['indicators']['vol20']}"]
                          + ([f"Suggested size at 1% risk: {size['quantity']} shares"] if size else []),
                          [] if risk_ok else ["Risk/reward or volatility outside limits"], [],
                          "APPROVE" if risk_ok else "REJECT"))
    # 6 Portfolio
    conc = portfolio_weight > 0.2
    agents.append(_report("Portfolio Manager", f"Existing weight in this name: {portfolio_weight:.0%}",
                          [], ["Concentration above 20%"] if conc else [], [], "REDUCE" if conc else "OK"))

    # 7 Final: independent checks, not a vote count.
    vetoes = []
    if sig["data_quality"]["status"] != "pass":
        vetoes.append("Data quality is not 'pass'")
    if agents[4]["recommendation"] == "REJECT":
        vetoes.append("Risk Manager rejected")
    if sig["action"] == "BUY" and conc:
        vetoes.append("Position already concentrated")
    if sig["action"] == "BUY" and not (row["close"] > row["sma50"] if pd.notna(row["sma50"]) else False):
        vetoes.append("Price below SMA50: no long entries against the intermediate trend")
    if sig["action"] == "BUY" and ml_ok and ml["p_up"] < 0.45:
        vetoes.append(f"ML model disagrees (P(up) {ml['p_up']:.0%})")
    decision = "NO TRADE" if vetoes and sig["action"] == "BUY" else sig["action"]
    if decision == "SELL" and market in ("NP", "IN"):
        note = "SELL means exit/avoid (no retail short selling assumed)."
    else:
        note = None
    final = _report("Final Decision Analyst",
                    f"Signal engine said {sig['action']}; after independent checks: {decision}",
                    [sig["explanation"]] + ([note] if note else []), vetoes, base_lim, decision)
    return {"symbol": symbol, "market": market, "agents": agents, "final": final, "signal": sig,
            "llm_used": False, "ml_used": ml_ok}
