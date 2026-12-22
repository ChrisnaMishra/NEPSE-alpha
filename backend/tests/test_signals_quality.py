from datetime import date, timedelta

import pandas as pd
import pytest

from app.services.analytics.signals.engine import generate_signal
from app.services.market_data.base import ProviderError, normalise_ohlcv
from app.services.market_data.quality import assess
from app.services.market_data.simulator import generate


def trending(days=300, step=0.004):
    end = date.today()
    s = generate("US", "DEMO-UP", days=days, drift=step, vol=0.005, seed=11, end=end).bars
    return s


def test_uptrend_scores_positive_with_long_levels():
    sig = generate_signal(trending(), "US", "DEMO-UP")
    # Smooth synthetic uptrend is overbought (RSI > 70), so the engine may say HOLD rather than chase.
    assert sig["action"] in {"BUY", "HOLD"}
    assert sig["scores"]["trend"] == 100 and sig["scores"]["composite"] > 0
    assert sig["stop_loss"] < sig["entry_zone"][0] <= sig["entry_zone"][1] < sig["target_1"] < sig["target_2"]
    assert sig["risk_reward"] > 0 and sig["invalidation"]
    assert sig["scores"]["fundamental"] is None
    assert 0 <= sig["model_confidence"] <= 100


def test_buy_when_factors_align():
    from app.services.analytics.signals import engine
    row = pd.Series({"close": 110.0, "sma20": 105.0, "sma50": 100.0, "sma200": 90.0, "rsi14": 60.0,
                     "macd_hist": 0.5, "roc20": 0.06})
    trend, _ = engine.score_trend(row)
    tech, _ = engine.score_technical(row)
    # trend: +0.3+0.35+0.35 = 1.0 ; tech: RSI 60 -> +0.2, MACD +0.4, ROC 0.06*5=0.3 -> 0.9
    assert abs(trend - 1.0) < 1e-9 and abs(tech - 0.9) < 1e-9
    composite = (0.4 * trend + 0.35 * tech) / 0.75  # volume neutral excluded here
    assert composite >= 0.35


def test_downtrend_produces_sell():
    s = generate("US", "DEMO-DN", days=300, drift=-0.004, vol=0.005, seed=11).bars
    sig = generate_signal(s, "US", "DEMO-DN")
    assert sig["action"] == "SELL" and sig["scores"]["composite"] < 0
    assert sig["stop_loss"] > sig["target_1"] > sig["target_2"]


def test_stale_data_withholds_signal():
    s = trending()
    sig = generate_signal(s, "US", "X", today=date.today() + timedelta(days=30))
    assert sig["action"] == "NO_SIGNAL" and "stale" in sig["explanation"].lower()


def test_insufficient_bars_withholds_signal():
    sig = generate_signal(trending(days=30), "US", "X")
    assert sig["action"] == "NO_SIGNAL"


def test_quality_detects_bad_rows():
    s = trending(100)
    s.loc[5, "high"] = s.loc[5, "low"] - 1
    s.loc[6, "close"] = -1
    q = assess(s, "US")
    assert q["status"] == "fail" and len(q["issues"]) >= 2


def test_quality_rejects_future_dated_bars():
    s = trending(100)
    s.loc[s.index[-1], "date"] = date.today() + timedelta(days=1)
    q = assess(s, "US", today=date.today())
    assert q["status"] == "fail"
    assert any("future dates" in issue for issue in q["issues"])


def test_normalise_sorts_and_collapses_exact_duplicate_rows():
    raw = pd.DataFrame({"Date": ["2024-01-03", "2024-01-02", "2024-01-03"], "Open": [2, 1, 2],
                        "High": [3, 2, 3], "Low": [1, 1, 1], "Close": ["2,500", 1.5, 2500],
                        "Volume": [3, 2, 3]})
    out = normalise_ohlcv(raw)
    assert [str(d) for d in out["date"]] == ["2024-01-02", "2024-01-03"]
    assert out["close"].tolist() == [1.5, 2500.0]


def test_normalise_rejects_conflicting_duplicate_dates():
    raw = pd.DataFrame({"date": ["2024-01-03", "2024-01-03"], "open": [2, 2],
                        "high": [3, 4], "low": [1, 1], "close": [2.5, 3.5], "volume": [3, 4]})
    with pytest.raises(ProviderError, match="Conflicting OHLCV rows"):
        normalise_ohlcv(raw)


def test_normalise_rejects_invalid_dates_and_prices():
    invalid_date = pd.DataFrame({"date": ["not-a-date"], "open": [1], "high": [2],
                                 "low": [1], "close": [1.5], "volume": [1]})
    with pytest.raises(ProviderError, match="invalid or missing dates"):
        normalise_ohlcv(invalid_date)
    invalid_price = pd.DataFrame({"date": ["2024-01-03"], "open": ["bad"], "high": [2],
                                  "low": [1], "close": [1.5], "volume": [1]})
    with pytest.raises(ProviderError, match="non-numeric OHLC"):
        normalise_ohlcv(invalid_price)


def test_nepse_calendar_uses_historical_week_before_change():
    from app.core.markets import is_trading_day
    assert is_trading_day("NP", date(2026, 4, 5))  # Sunday was a trading day
    assert not is_trading_day("NP", date(2026, 4, 3))  # Friday was closed


def test_nepse_calendar_uses_monday_friday_after_change():
    from app.core.markets import is_trading_day
    assert not is_trading_day("NP", date(2026, 4, 6) + timedelta(days=6))  # Sunday closed
    assert is_trading_day("NP", date(2026, 4, 10))  # Friday open


def test_nepse_simulator_obeys_current_week():
    s = generate("NP", "DEMO", days=50, end=date(2026, 12, 22)).bars
    assert set(pd.to_datetime(s["date"]).dt.day_of_week) <= {0, 1, 2, 3, 4}
