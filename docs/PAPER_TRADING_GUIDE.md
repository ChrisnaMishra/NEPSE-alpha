# Paper trading guide

1. **Paper Trading** page → choose market in the top bar → *Create paper account* with virtual cash.
2. Pick a symbol, side and quantity (NEPSE: multiples of 10) → *Place paper BUY/SELL*.

Rules enforced by `services/paper_trading/engine.py`:
* Fill price = latest **recorded close**; the order stores the bar date, source and `data_status`.
* Every fill is labelled `SIMULATED_FILL`.
* Refused when: no price, price older than `STALE_AFTER_DAYS`, insufficient cash, selling more
  than held (no shorting), wrong lot size, index instruments, or market mismatch.
* Average cost includes buy fees; realised P/L is net of sell fees.
* `REAL_TRADING_ENABLED` is a code constant `False`; a test asserts it.
