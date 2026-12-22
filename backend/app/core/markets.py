"""Market definitions: exchanges, currencies, time zones, trading days.

Exchange weekdays can change. NEPSE's published 2026 schedule moved trading
from Sunday-Thursday to Monday-Friday effective 2026-04-06. Keep the effective
date here so historical coverage checks use the correct regime.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time
from zoneinfo import ZoneInfo


@dataclass(frozen=True)
class Market:
    code: str
    name: str
    exchanges: tuple[str, ...]
    currency: str
    timezone: str
    open_time: time
    close_time: time
    trading_weekdays: tuple[int, ...]  # Monday=0 ... Sunday=6 (current regime)
    indices: tuple[str, ...]


NEPSE_WEEKDAY_CHANGE = date(2026, 4, 6)
NEPSE_PRE_CHANGE_WEEKDAYS = (6, 0, 1, 2, 3)  # Sunday-Thursday
NEPSE_CURRENT_WEEKDAYS = (0, 1, 2, 3, 4)  # Monday-Friday

MARKETS: dict[str, Market] = {
    "NP": Market(
        "NP", "Nepal", ("NEPSE",), "NPR", "Asia/Kathmandu", time(11, 0), time(15, 0),
        NEPSE_CURRENT_WEEKDAYS, ("NEPSE",),
    ),
    "IN": Market(
        "IN", "India", ("NSE", "BSE"), "INR", "Asia/Kolkata", time(9, 15), time(15, 30),
        (0, 1, 2, 3, 4), ("NIFTY 50", "SENSEX"),
    ),
    "US": Market(
        "US", "United States", ("NYSE", "NASDAQ"), "USD", "America/New_York", time(9, 30), time(16, 0),
        (0, 1, 2, 3, 4), ("S&P 500", "NASDAQ Composite"),
    ),
}

_HOLIDAYS: dict[str, set[date]] = {code: set() for code in MARKETS}


def get_market(code: str) -> Market:
    try:
        return MARKETS[code.upper()]
    except KeyError as exc:
        raise ValueError(f"Unknown market '{code}'. Expected one of {sorted(MARKETS)}") from exc


def register_holidays(market_code: str, days: list[date]) -> None:
    _HOLIDAYS[get_market(market_code).code].update(days)


def set_holidays(market_code: str, days: list[date]) -> None:
    """Replace the in-memory holiday set for a market (used after DB load/import)."""
    _HOLIDAYS[get_market(market_code).code] = set(days)


def trading_weekdays(market_code: str, day: date) -> tuple[int, ...]:
    """Return the effective weekday regime for a market on a given date."""
    code = get_market(market_code).code
    if code == "NP":
        return NEPSE_PRE_CHANGE_WEEKDAYS if day < NEPSE_WEEKDAY_CHANGE else NEPSE_CURRENT_WEEKDAYS
    return get_market(code).trading_weekdays


def is_trading_day(market_code: str, day: date) -> bool:
    m = get_market(market_code)
    return day.weekday() in trading_weekdays(m.code, day) and day not in _HOLIDAYS[m.code]


def market_session(market_code: str, now: datetime | None = None) -> dict:
    """Return whether the market is open right now (exchange local time). Holidays only
    count if registered; the response says so."""
    m = get_market(market_code)
    tz = ZoneInfo(m.timezone)
    local = (now or datetime.now(tz)).astimezone(tz)
    trading_day = is_trading_day(m.code, local.date())
    is_open = trading_day and m.open_time <= local.time() < m.close_time
    return {
        "market": m.code,
        "name": m.name,
        "local_time": local.isoformat(timespec="minutes"),
        "timezone": m.timezone,
        "is_trading_day": trading_day,
        "is_open": is_open,
        "holidays_loaded": len(_HOLIDAYS[m.code]) > 0,
        "note": None if _HOLIDAYS[m.code] else "Exchange holiday calendar not loaded; status ignores holidays.",
    }
