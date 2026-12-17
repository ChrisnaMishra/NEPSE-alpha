"""Market-specific transaction cost models.

IMPORTANT: Regulatory fees and broker commissions change. The defaults below are
configurable starting points compiled for this project and MUST be verified against
your broker's current schedule before you rely on cost-sensitive results.
Every model returns an itemised breakdown so the numbers can be audited.
"""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class FeeBreakdown:
    items: dict[str, float] = field(default_factory=dict)

    @property
    def total(self) -> float:
        return round(sum(self.items.values()), 4)

    def as_dict(self) -> dict:
        return {"items": {k: round(v, 4) for k, v in self.items.items()}, "total": self.total}


class FeeModel:
    market = "GENERIC"

    def calculate(self, side: str, quantity: float, price: float) -> FeeBreakdown:
        raise NotImplementedError


@dataclass
class FlatBpsFeeModel(FeeModel):
    """Simple percentage cost, used by the backtester when the user overrides costs."""
    bps: float = 10.0
    market: str = "GENERIC"

    def calculate(self, side: str, quantity: float, price: float) -> FeeBreakdown:
        return FeeBreakdown({"commission": quantity * price * self.bps / 10_000})


@dataclass
class NepseFeeModel(FeeModel):
    """NEPSE equity: tiered broker commission (SEBON schedule), SEBON fee, DP charge.
    Capital gains tax is computed on realised gains separately (not a per-trade fee)."""
    market: str = "NP"
    # (upper bound of transaction value in NPR, commission rate)
    tiers: tuple[tuple[float, float], ...] = (
        (50_000, 0.0036),
        (500_000, 0.0033),
        (2_000_000, 0.0031),
        (10_000_000, 0.0027),
        (float("inf"), 0.0024),
    )
    min_commission: float = 10.0
    sebon_fee_rate: float = 0.00015
    dp_charge: float = 25.0

    def calculate(self, side: str, quantity: float, price: float) -> FeeBreakdown:
        value = quantity * price
        rate = next(r for bound, r in self.tiers if value <= bound)
        return FeeBreakdown({
            "broker_commission": max(value * rate, self.min_commission),
            "sebon_fee": value * self.sebon_fee_rate,
            "dp_charge": self.dp_charge,
        })


@dataclass
class IndiaDeliveryFeeModel(FeeModel):
    """NSE equity delivery with a discount broker (zero delivery brokerage)."""
    market: str = "IN"
    brokerage_rate: float = 0.0
    stt_rate: float = 0.001            # both sides, delivery
    exchange_txn_rate: float = 0.0000297
    sebi_rate: float = 0.000001        # Rs 10 per crore
    stamp_duty_buy_rate: float = 0.00015
    gst_rate: float = 0.18             # on brokerage + exchange + SEBI fees

    def calculate(self, side: str, quantity: float, price: float) -> FeeBreakdown:
        value = quantity * price
        brokerage = value * self.brokerage_rate
        exch = value * self.exchange_txn_rate
        sebi = value * self.sebi_rate
        items = {
            "brokerage": brokerage,
            "stt": value * self.stt_rate,
            "exchange_txn": exch,
            "sebi_fee": sebi,
            "gst": (brokerage + exch + sebi) * self.gst_rate,
        }
        if side.upper() == "BUY":
            items["stamp_duty"] = value * self.stamp_duty_buy_rate
        return FeeBreakdown(items)


@dataclass
class USFeeModel(FeeModel):
    """US equities with a zero-commission broker. SEC fee and FINRA TAF apply to sells."""
    market: str = "US"
    commission_per_share: float = 0.0
    sec_fee_rate: float = 0.0000278    # changes periodically; verify
    finra_taf_per_share: float = 0.000166
    finra_taf_max: float = 8.30

    def calculate(self, side: str, quantity: float, price: float) -> FeeBreakdown:
        items = {"commission": quantity * self.commission_per_share}
        if side.upper() == "SELL":
            items["sec_fee"] = quantity * price * self.sec_fee_rate
            items["finra_taf"] = min(quantity * self.finra_taf_per_share, self.finra_taf_max)
        return FeeBreakdown(items)


def fee_model_for(market: str) -> FeeModel:
    return {"NP": NepseFeeModel, "IN": IndiaDeliveryFeeModel, "US": USFeeModel}.get(
        market.upper(), FlatBpsFeeModel
    )()


# Lot / quantity rules used by paper trading and the backtester.
MIN_LOT = {"NP": 10, "IN": 1, "US": 1}
