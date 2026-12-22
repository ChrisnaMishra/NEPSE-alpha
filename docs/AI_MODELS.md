# AI and models

## What is implemented
* **Signal engine** (`services/analytics/signals/engine.py`): deterministic multi-factor scoring.
  * Trend (40%): close vs SMA20/50/200.
  * Technical (35%): RSI zones, MACD histogram sign, 20-day rate of change.
  * Volume (10%): volume vs 20-day average, signed by day direction.
  * Fundamental (15%): P/E, P/B, used only when present; otherwise excluded and reported.
  * Composite >= 0.35 → BUY, <= -0.35 → SELL, else HOLD.
  * Levels: ATR(14)-based stop (2×ATR), targets (2× and 4×ATR).
  * `model_confidence` = factor agreement and strength (0-100). **Not a probability of profit.**
* **Analyst team** (`services/ai_assistant/team.py`): seven deterministic roles. The final analyst
  vetoes BUYs on non-pass data quality, Risk Manager rejection, concentration >20%, or price below SMA50.
* **Assistant** (`services/ai_assistant/assistant.py`): intent routing over stored data only.
* **ML pipeline** (`services/analytics/ml/`), trained from the **Research → ML Lab** page or `POST /api/ml/train`.
  * Target: P(close[t+h] > close[t]), h = 5 bars by default, **before costs**.
  * Features (13, all causal, tested): 1/5/20/60-bar returns, RSI14, MACD histogram / price,
    distance from SMA20/50/200, 20-day volatility, volume ratio, ATR / price, Bollinger position.
  * Validation: expanding **walk-forward** over dates (all symbols of a market pooled), 5 folds,
    a **purge gap of h dates** between train and test so no training label overlaps the test period.
  * Candidates: logistic regression and histogram gradient boosting (scikit-learn); XGBoost
    is used too if installed (`requirements-ml-extra.txt`). "Auto" picks the best out-of-sample AUC.
  * Baselines, scored on the same out-of-sample rows: the rule engine's composite mapped to
    0.5 + composite/2, and the training-set base rate.
  * **Promotion gate** (all must hold, else the model is stored as `rejected` and never used):
    out-of-sample rows >= 300; AUC >= 0.53; AUC beats the rule engine by >= 0.02; Brier score
    below the base-rate forecast; **no simulated data** in the training set.
  * Report: per-model AUC / Brier / log loss / accuracy, per-fold results, 10-bin calibration
    table, and mean forward return when P >= 0.55 vs overall (before costs).
  * Serving: the newest approved model per market and horizon (older ones auto-retire). The
    artifact's SHA-256 is checked before loading; on mismatch the signal falls back to rules.
  * Effect on signals: rules still decide BUY/SELL/HOLD. With an approved model,
    `model_confidence` on BUY/SELL becomes the model probability for that direction and
    `confidence_source = ml_calibrated_probability`; the Quant Analyst reports it, and the final
    analyst vetoes a BUY if P(up) < 0.45.

## What is NOT implemented (honest status)
* With only DEMO (simulated) data, every trained model is rejected by design. Import real
  history for at least ~5 stocks and ~1.5 years to get a meaningful evaluation.
* Microsoft Qlib, FinRL, TradingAgents: **not integrated**. Assessment:
  * Qlib (MIT): checked 2026-12-17. `pyqlib` 0.9.7 ships wheels for CPython 3.12 Linux but **none for
    Python 3.15** (this dev machine), so it cannot run in the main environment. It also brings its own
    data format and many heavy dependencies. Decision: not integrated; the in-house walk-forward pipeline
    covers the needed evaluation. Revisit as a separate Python 3.12 research container if needed.
  * FinRL (MIT): reinforcement learning; high overfitting risk; research use only.
  * TradingAgents (Apache-2.0): multi-agent LLM framework; needs paid LLM API calls.
* LLM: `LLM_PROVIDER=none`. A Claude Pro subscription does **not** include API access. An API
  provider can be plugged into `services/ai_assistant/llm.py` if you choose to pay for one.

## Leakage controls
Indicators are causal (tested). The backtester fills at the next bar's open (tested). ML uses
walk-forward validation with a purge gap only; there is no random train/test split anywhere.
Tests check that features are causal, that folds never overlap and that the purge gap is at least the horizon, and that the gate rejects a
random walk and accepts a series with a planted, learnable effect.

## Honest limits of the probability
An approved model's probability is calibrated only on the past period it was tested on. AUC
around 0.55 is a small edge. Results ignore costs, and regimes change. It is an input to the
decision, never a guaranteed probability of profit.
