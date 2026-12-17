# AI and models

## What is implemented
* **Signal engine** (`services/signals/engine.py`): deterministic multi-factor scoring.
  * Trend (40%): close vs SMA20/50/200.
  * Technical (35%): RSI zones, MACD histogram sign, 20-day rate of change.
  * Volume (10%): volume vs 20-day average, signed by day direction.
  * Fundamental (15%): P/E, P/B, used only when present; otherwise excluded and reported.
  * Composite >= 0.35 → BUY, <= -0.35 → SELL, else HOLD.
  * Levels: ATR(14)-based stop (2×ATR), targets (2× and 4×ATR).
  * `model_confidence` = factor agreement and strength (0-100). **Not a probability of profit.**
* **Analyst team** (`services/ai_agents/team.py`): seven deterministic roles. The final analyst
  vetoes BUYs on non-pass data quality, Risk Manager rejection, concentration >20%, or price below SMA50.
* **Assistant** (`services/ai_agents/assistant.py`): intent routing over stored data only.

## What is NOT implemented (honest status)
* No machine-learning model is trained or used. The signal payload says `ml_model.status = not_trained`.
* Microsoft Qlib, FinRL, TradingAgents, XGBoost, scikit-learn: **not integrated**. Assessment:
  * Qlib (MIT): powerful, but heavy, and lags new Python versions. Needs a clean daily dataset first.
  * FinRL (MIT): reinforcement learning; high overfitting risk; research use only.
  * TradingAgents (Apache-2.0): multi-agent LLM framework; needs paid LLM API calls.
  * XGBoost / scikit-learn: the right first step. Plan: walk-forward trained classifier for 5-day
    forward return sign, purged/embargoed splits, compared against the rule engine baseline.
* LLM: `LLM_PROVIDER=none`. A Claude Pro subscription does **not** include API access. An API
  provider can be plugged into `services/ai_agents/llm.py` if you choose to pay for one.

## Leakage controls
Indicators are causal (tested). The backtester fills at the next bar's open (tested). Future ML
work must use walk-forward validation only.
