# Backtesting: what the numbers can and cannot tell you

Every `/api/backtest/run` response carries a `limitations` list with the points below.

- **Survivorship bias.** The tradable universe is today's NSE instrument master. Stocks that were delisted,
  merged or suspended during the test period do not appear, so a backtest on a name that exists today
  quietly excludes the losers. Treat results as optimistic. Fixing this needs a point-in-time
  constituents/delisting dataset, which no integrated provider supplies.
- **Unadjusted prices.** Broker candles are not guaranteed to be adjusted for splits, bonuses or dividends.
- **No out-of-sample validation.** Parameters are defaults, but no walk-forward test is performed.
- **Cost model.** Flat fee and slippage per side. No tax, impact cost or liquidity limits.
- **Execution.** Signals fill at the next session's open (no look-ahead).

Backtests are for education, not a forecast.
