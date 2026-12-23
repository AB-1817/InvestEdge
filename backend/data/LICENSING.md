# Market data: licensing and provenance

This file records what each data source is, what it is allowed to be used for, and what the code does about it.
**It is an engineering note, not legal advice.** Get the vendor agreements reviewed before charging users or
showing data publicly.

| Provider | Role | Status in code | Redistribution |
|---|---|---|---|
| Upstox (REST v2) | Primary | Implemented, tested against hand-written fixtures only | Retail API terms. Displaying quotes to your own end users in a hosted product is typically *not* covered. Confirm with Upstox. |
| Angel One SmartAPI | Fallback | Implemented, tested against hand-written fixtures only | Same caveat as above. |
| Groww, Zerodha Kite | Optional | Stub. Never serves data. | Kite Connect is a paid personal-use API. |
| TrueData | Intended licensed feed | Stub. Never serves data. | Vendor feeds with a redistribution clause are the route to a public launch. |
| yfinance | Development only | Excluded when `ENVIRONMENT=production` | Unofficial scraper of Yahoo Finance. Not licensed for redistribution. |
| NSE corporate-filing RSS | Opportunity Radar | Implemented (`backend/filings/`). Parsing tested against hand-written samples, and checked once by hand against the live feeds. | NSE publishes these as public RSS feeds. Their terms for redistributing them inside a commercial product have **not** been confirmed. Check before launch. Filings are shown with a link to NSE's own document. |

## Rules the code enforces
- Production fails at startup unless Upstox or Angel credentials are configured, and never builds the yfinance provider.
- Every response carries `source` (provider name) and `as_of` (last candle date or fetch time). Cache hits keep the original values.
- No provider configured, or every provider failing, yields HTTP 503 with `{"status":"unavailable","as_of","source","reason","attempts"}`. There is no hardcoded fallback.
- Fundamentals, analyst targets, earnings dates and news have **no licensed source yet**. They are available only through the dev provider. In production those features report "unavailable".

## Data-quality notes
- Broker candles are **not adjusted** for splits or dividends. yfinance (`auto_adjust=True`) was. Indicator and backtest values computed across a corporate action will differ from before. Adjustment needs a corporate-actions source.
- Daily bars only. Intraday is not wired.
- Upstox access tokens expire daily. Until Phase 4 (per-user OAuth), `UPSTOX_ACCESS_TOKEN` is one app-level token that must be refreshed out of band.
- The instrument master (`NSE.json.gz`, public Upstox asset) is loaded at startup and refreshed every 24 hours. Production refuses to start if it cannot be loaded.
- Fixtures in `backend/tests/fixtures/market_data.json` follow the vendors' documented response shapes. They were not recorded from live accounts. Run each adapter once against a real account before relying on it.
