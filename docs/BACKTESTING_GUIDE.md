# Backtesting guide

UI: **Backtesting** page. API: `POST /api/backtest`.

## Mechanics
* Long-only, all-in position sizing (one position at a time).
* Signal on bar *t* close → fill at bar *t+1* **open** ± slippage (no look-ahead).
* Costs: the market fee model (default) or a flat bps cost.
* Lot size: NEPSE 10 units; India/US 1.
* Benchmark: buy-and-hold on the same symbol, same costs.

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
