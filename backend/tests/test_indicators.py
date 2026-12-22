"""Indicator values checked against hand-calculated examples (see comments)."""
import math

import numpy as np
import pandas as pd
import pytest

from app.services.analytics.indicators.core import atr, bollinger, ema, macd, rsi, sma


def s(vals):
    return pd.Series(vals, dtype=float)


def test_sma():
    out = sma(s([1, 2, 3, 4, 5]), 3)
    assert out.isna().tolist()[:2] == [True, True]
    assert out.tolist()[2:] == [2.0, 3.0, 4.0]


def test_ema_seeded_with_sma():
    # n=3 -> alpha=0.5; seed at index 2 = mean(1,2,3)=2; then 0.5*4+0.5*2=3; 0.5*5+0.5*3=4
    out = ema(s([1, 2, 3, 4, 5]), 3)
    assert out.tolist()[2:] == [2.0, 3.0, 4.0]


def test_rsi_wilder_hand_example():
    # closes 1,2,3,2,3,4 ; n=2 ; deltas +1,+1,-1,+1,+1
    # idx2: avgG=1, avgL=0 -> 100 ; idx3: G=.5,L=.5 -> 50 ; idx4: G=.75,L=.25 -> 75 ; idx5: G=.875,L=.125 -> 87.5
    out = rsi(s([1, 2, 3, 2, 3, 4]), 2)
    assert out.tolist()[2:] == pytest.approx([100.0, 50.0, 75.0, 87.5])


def test_rsi_bounds_random():
    rng = np.random.default_rng(1)
    out = rsi(s(100 + rng.normal(0, 1, 300).cumsum()), 14).dropna()
    assert ((out >= 0) & (out <= 100)).all()


def test_macd_is_ema_difference():
    c = s(np.linspace(10, 50, 60))
    m = macd(c, 3, 6, 2)
    exp = ema(c, 3) - ema(c, 6)
    pd.testing.assert_series_equal(m["macd"], exp, check_names=False)


def test_bollinger_population_std():
    b = bollinger(s([1, 2, 3, 4]), 4, 2)
    sd = math.sqrt(((np.array([1, 2, 3, 4]) - 2.5) ** 2).mean())  # 1.118...
    assert b["upper"].iloc[-1] == pytest.approx(2.5 + 2 * sd)
    assert b["lower"].iloc[-1] == pytest.approx(2.5 - 2 * sd)


def test_atr_hand_example():
    df = pd.DataFrame({"high": [10, 11, 12, 11], "low": [9, 10, 10, 9], "close": [9.5, 10.5, 11, 10]})
    # TR (from bar1): max(1, |11-9.5|, |10-9.5|)=1.5 ; max(2,|12-10.5|,|10-10.5|)=2 ; max(2,|11-11|,|9-11|)=2
    # n=2: seed at bar2 = (1.5+2)/2 = 1.75 ; bar3 = 0.5*2 + 0.5*1.75 = 1.875
    out = atr(df, 2)
    assert out.tolist()[2:] == pytest.approx([1.75, 1.875])


def test_indicators_are_causal():
    rng = np.random.default_rng(7)
    c = s(100 + rng.normal(0, 1, 200).cumsum())
    full = rsi(c, 14)
    c2 = c.copy()
    c2.iloc[150:] = 999  # change the future
    assert full.iloc[:150].equals(rsi(c2, 14).iloc[:150])
