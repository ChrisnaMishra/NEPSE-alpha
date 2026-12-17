# Backtesting guide

UI: **Backtesting** page (Single stock / Portfolio toggle). API: `POST /api/backtest`, `POST /api/backtest/portfolio`.

## Mechanics
* Long-only, all-in position sizing (one position at a time).
* Signal on bar *t* close → fill at bar *t+1* **open** ± slippage (no look-ahead).
* Costs: the market fee model (default) or a flat bps cost.
* Lot size: NEPSE 10 units; India/US 1.
* Benchmark: buy-and-hold on the same symbol, same costs.

## Portfolio backtests (multi-stock)
* Same strategies, run on many stocks of one market (all stocks if none selected, max 50) with **shared cash**.
* Each day, exits are processed first and then entries, all at that stock's next-bar open ± slippage.
* Sizing:
  * `equal`: each new position gets min(cash, previous-close equity / max_positions).
  * `risk`: fixed-fractional. Risk `risk_fraction` of equity between entry and a 2×ATR14 stop
    (ATR from the decision bar), capped at `max_position_fraction` of equity.
  * Both round down to the market lot size and never spend more cash than is available, fees included.
* Benchmark: equal-weight buy-and-hold of the same stocks with the same costs.
* Tested: hand examples for equal weighting and exit-then-entry cash reuse, the ATR risk cap, and no look-ahead.
* The `risk` stop is used **only for sizing**. Exits come from the strategy, not from a stop order.

## Strategies
| Name | Rule | Defaults |
|---|---|---|
| sma_crossover | Long when SMA(fast) > SMA(slow) | fast 20, slow 50 |
| rsi_reversion | Buy RSI < low, exit RSI > high | 14, 30, 55 |
| buy_and_hold | Benchmark | |

## Metrics
Total & annualised return (252 days/yr), max drawdown, Sharpe and Sortino (rf = 0, daily,
annualised ×√252), win rate, profit factor, trade count, average trade P/L, fees paid.

## Fee models (verify against your broker; rates change)
* **NEPSE**: tiered commission 0.36% (≤50k) / 0.33% (≤5L) / 0.31% (≤20L) / 0.27% (≤1Cr) / 0.24%,
  min Rs 10; SEBON 0.015%; DP Rs 25 per transaction. CGT is not yet applied.
* **India delivery**: brokerage 0, STT 0.1% both sides, exchange 0.00297%, SEBI 0.0001%,
  stamp 0.015% on buy, GST 18% on brokerage + exchange + SEBI.
* **US**: commission 0, SEC fee on sells, FINRA TAF on sells (capped).

## Caveats
Hypothetical results. No survivorship-bias control, no corporate-action adjustment, no partial fills,
no liquidity limits. Do not treat results as actual trading performance.
