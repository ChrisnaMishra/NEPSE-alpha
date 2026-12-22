"""Read a user's NEPSE shares from tables pasted or saved from MeroShare or TMS.

Nothing is saved here and the original text is not kept. Columns are matched by name:
- MeroShare "My Shares": Scrip, Current Balance (no purchase price)
- MeroShare "My WACC": Scrip Name, WACC Calculated Quantity, WACC Rate, Total Cost Of Capital
- TMS and other tables: common names such as Symbol, Quantity, Avg Price
"""
from __future__ import annotations

import csv
import io
import re

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.models import Holding, Instrument
from app.services.market_data.storage import get_or_create_instrument

MARKET = "NP"
MAX_ROWS = 500
MAX_NUMBER = 1e12
SYMBOL = re.compile(r"[A-Z0-9][A-Z0-9\-.&_]{0,31}")

# In order of preference: the first name found in the header is used.
SYMBOL_COLS = ["scrip", "scrip name", "script", "symbol", "stock symbol", "security", "stock", "instrument"]
BALANCE_COLS = ["current balance", "cds total balance", "total balance", "tms balance", "balance", "holding quantity",
                "holdings", "quantity", "qty", "total quantity", "units", "kitta"]
WACC_QTY_COLS = ["wacc calculated quantity"]
COST_COLS = ["wacc rate", "wacc", "avg price", "average price", "avg cost", "average cost", "avg rate", "average rate",
             "avg buy price", "average buy price", "avg purchase price", "buy price", "cost price", "purchase price"]
TOTAL_COST_COLS = ["total cost of capital", "total cost", "cost value", "investment", "total investment"]
# These are lists of trades. Reading a trade as a holding would give a wrong share count.
TRADE_COLS = {"transaction date", "trade date", "transaction quantity", "credit quantity", "debit quantity",
              "buy/sell", "buy / sell", "side", "contract no", "contract number", "order id", "order no"}


class ImportProblem(ValueError):
    """The message is shown to the user as it is."""


def _name(cell: str) -> str:
    return re.sub(r"[\s.]+", " ", cell.replace("_", " ")).strip().lower()


def _number(cell: str) -> float | None:
    s = re.sub(r"(?i)^(rs|npr)\.?\s*", "", cell.strip()).replace(",", "").strip()
    if not re.fullmatch(r"\d*\.?\d+|\d+\.", s):
        return None
    value = float(s)
    return value if value <= MAX_NUMBER else None


def _symbol(cell: str) -> str | None:
    """'NABIL', 'NABIL - Nabil Bank' and 'NICAD 85/86' become NABIL, NABIL and NICAD8586."""
    s = re.sub(r"[\s/]+", "", re.split(r"\s+-\s+|\(", cell.strip().upper())[0])
    return s if SYMBOL.fullmatch(s) and re.search(r"[A-Z]", s) and not s.startswith("TOTAL") else None


def _cells(text: str) -> list[list[str]]:
    lines = [x for x in text.lstrip("\ufeff").splitlines() if x.strip()]
    if any("\t" in x for x in lines):
        delimiter = "\t"
    else:
        delimiter = ";" if sum(x.count(";") for x in lines) > sum(x.count(",") for x in lines) else ","
    if not any(delimiter in x for x in lines):
        return [x.split() for x in lines]
    try:
        return [[c.strip() for c in row] for row in csv.reader(io.StringIO("\n".join(lines)), delimiter=delimiter)]
    except csv.Error as exc:
        raise ImportProblem("This table could not be read. Save it as CSV, or copy and paste it.") from exc


def _pick(header: list[str], names: list[str]) -> int | None:
    return next((header.index(n) for n in names if n in header), None)


def parse_table(text: str) -> dict:
    """One table -> {"kind", "rows": {symbol: {"quantity", "avg_price"}}, "skipped": [...]}"""
    if text.startswith(("PK\x03\x04", "\xd0\xcf", "%PDF")) or "\x00" in text:
        raise ImportProblem("Excel and PDF files can't be read. Save the table as CSV, or copy and paste it.")
    rows = _cells(text)
    start = cost = total = None
    kind = "shares"
    for i, row in enumerate(rows[:30]):
        header = [_name(c) for c in row]
        sym = _pick(header, SYMBOL_COLS)
        if sym is None:
            continue
        if TRADE_COLS & set(header):
            raise ImportProblem("This looks like a list of trades, not the shares you hold now. "
                                "Use My Shares or My WACC in MeroShare, or the holdings page in TMS.")
        qty = _pick(header, WACC_QTY_COLS)
        if qty is not None:
            kind = "wacc"
        else:
            qty = _pick(header, BALANCE_COLS)
        if qty is None:
            continue
        cost, total, start = _pick(header, COST_COLS), _pick(header, TOTAL_COST_COLS), i + 1
        break
    if start is None:
        # No header row: accept only the simple form "SYMBOL quantity [average price]".
        filled = [r for r in rows if any(r)]
        if not filled or not all(len(r) in (2, 3) and _symbol(r[0]) and _number(r[1]) is not None for r in filled):
            raise ImportProblem("No share list found. Copy the whole table, including the row with the column names.")
        sym, qty, cost, start = 0, 1, 2, 0

    out: dict[str, dict] = {}
    skipped: list[str] = []
    for row in rows[start:]:
        def cell(i: int | None, row=row) -> str:
            return row[i] if i is not None and i < len(row) else ""

        raw = cell(sym)
        if not raw or any(_name(c).rstrip(" :") in ("total", "grand total") for c in row):
            continue
        symbol, quantity = _symbol(raw), _number(cell(qty))
        if symbol is None or quantity is None:
            skipped.append(raw[:40])
            continue
        if quantity == 0:
            continue
        price = _number(cell(cost)) or None
        if price is None and (whole := _number(cell(total))):
            price = round(whole / quantity, 4)
        if symbol in out:  # the same share in two DMAT accounts
            old = out[symbol]
            both = old["quantity"] + quantity
            price = (round((old["avg_price"] * old["quantity"] + price * quantity) / both, 4)
                     if old["avg_price"] and price else None)
            quantity = both
        out[symbol] = {"quantity": quantity, "avg_price": price}
    if not out:
        raise ImportProblem("No shares found in this table.")
    if len(out) > MAX_ROWS:
        raise ImportProblem(f"More than {MAX_ROWS} shares in one table.")
    return {"kind": kind, "rows": out, "skipped": skipped[:20]}


def _held(db: Session, user_id: int) -> dict[str, list[Holding]]:
    held: dict[str, list[Holding]] = {}
    q = select(Holding).join(Instrument).where(Holding.user_id == user_id, Instrument.market == MARKET).order_by(Holding.id)
    for h in db.scalars(q):
        held.setdefault(h.instrument.symbol, []).append(h)
    return held


def preview(db: Session, user_id: int, tables: list[str]) -> dict:
    """Combine the tables and compare them with what is saved. Changes nothing.

    The balance table decides which shares are held and how many; WACC adds the average cost.
    """
    parsed = [parse_table(t) for t in tables]
    merged: dict[str, dict] = {}
    for wanted in ("shares", "wacc"):
        for t in (p for p in parsed if p["kind"] == wanted):
            for symbol, r in t["rows"].items():
                if symbol not in merged:
                    if wanted == "wacc" and any(p["kind"] == "shares" for p in parsed):
                        continue  # sold since: it has a WACC but no balance
                    merged[symbol] = dict(r)
                elif merged[symbol]["avg_price"] is None:
                    merged[symbol]["avg_price"] = r["avg_price"]
    held = _held(db, user_id)
    rows = []
    for symbol, r in sorted(merged.items()):
        lots = held.get(symbol, [])
        quantity = sum(h.quantity for h in lots)
        average = round(sum(h.quantity * h.avg_price for h in lots) / quantity, 4) if quantity else None
        rows.append({"symbol": symbol, **r, "saved_quantity": quantity or None, "saved_avg_price": average})
    return {"rows": rows, "skipped": [s for p in parsed for s in p["skipped"]],
            "not_in_list": sorted(set(held) - set(merged))}


def save(db: Session, user_id: int, rows: list[dict]) -> dict:
    """Set each listed share to the given quantity and cost. Shares not listed stay as they are."""
    held = _held(db, user_id)
    added = updated = 0
    for r in rows:
        symbol = r["symbol"].upper()
        lots = held.get(symbol, [])
        if lots:
            keep = lots[0]
            if len(lots) > 1:
                db.execute(delete(Holding).where(Holding.id.in_([h.id for h in lots[1:]])))
                keep.purchase_date = None  # several purchases are now one line
            keep.quantity, keep.avg_price = r["quantity"], r["avg_price"]
            updated += 1
        else:
            inst = get_or_create_instrument(db, MARKET, symbol)
            if inst.is_index:
                db.rollback()
                raise ImportProblem(f"{symbol} is an index, not a share.")
            db.add(Holding(user_id=user_id, instrument_id=inst.id, quantity=r["quantity"], avg_price=r["avg_price"]))
            added += 1
    db.commit()
    return {"added": added, "updated": updated}
