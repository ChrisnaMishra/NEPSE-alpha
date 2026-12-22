import pandas as pd
import pytest

from app.core.config import REAL_TRADING_ENABLED, settings
from app.core.fees import IndiaDeliveryFeeModel, NepseFeeModel, USFeeModel
from app.services.risk_engine.sizing import max_drawdown, position_size


def test_real_trading_is_disabled():
    assert REAL_TRADING_ENABLED is False
    assert settings.real_trading_enabled is False


def test_nepse_fees():
    # 100 @ 400 = 40,000 -> 0.36% = 144 ; SEBON 0.015% = 6 ; DP 25 -> 175
    fb = NepseFeeModel().calculate("BUY", 100, 400)
    assert fb.items == pytest.approx({"broker_commission": 144, "sebon_fee": 6, "dp_charge": 25})
    assert fb.total == pytest.approx(175)


def test_nepse_tier_two():
    # 1000 @ 100 = 100,000 -> 0.33% = 330
    assert NepseFeeModel().calculate("BUY", 1000, 100).items["broker_commission"] == pytest.approx(330)


def test_india_delivery_buy():
    # 10 @ 1000 = 10,000: STT 10 ; exch 0.297 ; SEBI 0.01 ; GST 18% of 0.307 = 0.05526 ; stamp 1.5
    fb = IndiaDeliveryFeeModel().calculate("BUY", 10, 1000)
    assert fb.total == pytest.approx(10 + 0.297 + 0.01 + 0.05526 + 1.5, abs=1e-4)
    assert "stamp_duty" not in IndiaDeliveryFeeModel().calculate("SELL", 10, 1000).items


def test_us_fees_only_on_sell():
    assert USFeeModel().calculate("BUY", 100, 50).total == 0
    sell = USFeeModel().calculate("SELL", 100, 50)
    assert sell.items["sec_fee"] == pytest.approx(5000 * 0.0000278)
    assert sell.items["finra_taf"] == pytest.approx(0.0166)


def test_position_size_risk_bound():
    # capital 100k, 1% risk = 1000 ; entry 100, stop 95 -> 200 shares ; cap 20% -> 200 shares (tie -> risk)
    r = position_size(100_000, 0.01, 100, 95)
    assert r["quantity"] == 200 and r["risk_amount"] == 1000


def test_position_size_lot_and_cap():
    # risk allows 1000 shares, 20% cap allows 200 -> lot 10 -> 200
    r = position_size(100_000, 0.01, 100, 99, lot=10)
    assert r["quantity"] == 200 and r["binding_constraint"] == "max_position"


def test_max_drawdown():
    assert max_drawdown(pd.Series([100, 120, 90, 130])) == pytest.approx(-0.25)
