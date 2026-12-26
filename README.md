# InvestEdge

A research assistant for Indian listed equities: market data and indicators, AI answers over news and filings with citations, historical backtests, an earnings event study and a ledger of past signals.

**Not investment advice.** InvestEdge is not a SEBI-registered Research Analyst or Investment Adviser. See [Terms](frontend/src/legal/terms.md), [Privacy Notice](frontend/src/legal/privacy.md) and [AI use disclosure](frontend/src/legal/ai-disclosure.md). These are drafts that need review by a lawyer before launch.

[![Backend CI](https://github.com/AB-1817/InvestEdge/actions/workflows/backend-ci.yml/badge.svg)](https://github.com/AB-1817/InvestEdge/actions/workflows/backend-ci.yml)
[![Frontend CI](https://github.com/AB-1817/InvestEdge/actions/workflows/frontend-ci.yml/badge.svg)](https://github.com/AB-1817/InvestEdge/actions/workflows/frontend-ci.yml)

## Status

Pre-launch. The code runs and is tested, but some pieces have only been checked against fixtures or locally. See [What is and is not verified](#what-is-and-is-not-verified).

## What it does

- **Market data and indicators.** Prices, RSI, EMA, MACD and a market-regime reading. When no licensed data source answers, the API returns `{"status":"unavailable","as_of","source"}` and the UI shows "Data unavailable". Numbers are never invented.
- **Chat and multi-step analysis.** A root agent hands the question to specialist sub-agents (market data, technicals, fundamentals, news, portfolio, risk). They call tools through native tool calling. An optional critic pass checks the draft.
- **News and filings RAG.** Local embeddings (BAAI/bge-small-en-v1.5) in Postgres with pgvector. Answers must cite retrieved chunks. Below a similarity threshold the service refuses instead of guessing.
- **Opportunity Radar.** Company filings from NSE's RSS feeds (announcements, results, board meetings, insider trading and shareholding disclosures), each with a link to the exchange document. Types are descriptive tags (buyback, dividend, results, ...). There are no scores and no buy/sell labels. A ticker is shown only when NSE gives one or the company name matches the instrument master exactly.
- **Backtester.** Five simple strategies, next-open execution, flat fee and slippage. Every result lists its limitations, including survivorship bias. See [docs/BACKTESTING.md](docs/BACKTESTING.md).
- **Earnings event study and setup score.** Charts of revenue, profit, net worth and borrowings by quarter and year, and how the price moved across past results. The score is an uncalibrated heuristic and is not called a probability.
- **Signal track record.** A ledger of past signals, resolved against Nifty 50 after set horizons. Small samples are flagged.
- **Mutual funds.** Every open scheme from AMFI's daily NAV file: search, returns ranked within a SEBI category, rolling returns, falls, monthly-investment results, the yearly cost of a Regular plan, and the funds a user holds. Sector, index and other unlike funds are not ranked.
- **IPOs.** Main-board issues from SEBI's public filings: opening and closing dates, issue size, how much money goes to the company and how much to selling shareholders, what it is for, three years of results, and the company's own top risks, each read from its prospectus and linked to it. Price bands, subscription figures and SME issues are not covered yet.

## Stack

| Layer | Used |
|---|---|
| Frontend | React 18, TypeScript, Vite, React Router, TanStack Query, CSS modules |
| Backend | Python 3.11, FastAPI, SQLAlchemy and Alembic |
| Data | Postgres 15+ with pgvector in production; SQLite for local development. Redis for rate limits, budgets and the job queue |
| Auth | Supabase JWT; broker tokens encrypted with Fernet |
| LLM | Groq (default gpt-oss-120b), with optional Gemini fallback, through one shared client |
| Filings | NSE corporate-filing RSS feeds (terms for commercial redistribution unconfirmed) |
| Market data | Upstox or Angel One in production; yfinance in development only. See [backend/data/LICENSING.md](backend/data/LICENSING.md) |
| Telemetry | LLM call metrics in the database. Sentry and OpenTelemetry only if configured |
| Delivery | GitHub Actions, Docker, Google Cloud Run (API), GitHub Pages (frontend) |

## Architecture

![InvestEdge architecture: browser and Supabase Auth call a FastAPI service on Cloud Run, which hands questions to an agent layer backed by Groq (Gemini optional), stores data in Postgres with pgvector and Redis, and reads market data and filings from licensed or public sources](docs/architecture.svg)

Details: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Run it locally

You need Python 3.11, [uv](https://docs.astral.sh/uv/), Node 20 and a [Groq API key](https://console.groq.com).

```bash
# Backend
uv sync
cp .env.example backend/.env        # set GROQ_API_KEY, SUPABASE_URL, SUPABASE_ANON_KEY
cd backend && python -m uvicorn main:app --reload --port 8000

# Frontend (second terminal)
cd frontend
cp .env.example .env                # VITE_API_URL=http://localhost:8000, Supabase keys
npm install && npm run dev
```

Without `DATABASE_URL` the backend uses a local SQLite file and the RAG endpoints answer 503. Without Supabase settings every protected endpoint answers 503, because there is no way to sign in. Both are deliberate and logged at startup.

`docker-compose up --build` starts Postgres with pgvector, Redis, migrations, the API (port 8080) and the worker. It has not been run in CI.

To fill the vector store, an admin (Supabase `app_metadata.role = "admin"`) calls `POST /api/v2/rag/ingest`.

## Configuration

All backend settings are in [`backend/config.py`](backend/config.py) and listed in [`.env.example`](.env.example). With `ENVIRONMENT=production` the API refuses to start if any of these is missing: an LLM key (`GROQ_API_KEY` or `GEMINI_API_KEY`), `CORS_ORIGINS`, `REDIS_URL`, a Postgres `DATABASE_URL`, `SUPABASE_URL`, `SUPABASE_ANON_KEY`, `BROKER_TOKEN_KEY`, and credentials for Upstox or Angel One.

Frontend settings (`frontend/.env.example`): `VITE_API_URL` (required for production builds), Supabase keys, and the operator details shown in the legal pages (`VITE_OPERATOR_NAME`, `VITE_CONTACT_EMAIL`, `VITE_GRIEVANCE_OFFICER`, `VITE_JURISDICTION`, `VITE_LEGAL_DATE`). The legal pages show a warning until these are set. No LLM key ever goes in the frontend.

## Tests and checks

```bash
uv run pytest -q --cov              # 70% coverage gate
uv run ruff check backend conftest.py testing_auth.py
uv run mypy backend                  # strict; a few legacy modules are listed as overrides
cd frontend && npm run typecheck && npm test && npm run e2e
cd backend && python -m evals.run    # retrieval evals on a synthetic corpus
```

Tests make no live network calls. The Playwright tests stub the API and Supabase. Details of the eval harness are in [backend/evals/README.md](backend/evals/README.md).

## Deployment

The API is built and deployed to Cloud Run by [`backend-ci.yml`](.github/workflows/backend-ci.yml) after lint, types, tests and evals pass. The frontend is published to GitHub Pages by [`deploy.yml`](.github/workflows/deploy.yml). Setup steps are in [deploy/cloudrun/README.md](deploy/cloudrun/README.md).

## What is and is not verified

Verified by automated tests: authentication on every non-public route, the "unavailable" behaviour, RAG refusal and citation checks, backtest arithmetic, API contracts, frontend states.

Not verified yet:
- The Docker image build, the Cloud Run deploy job and `docker-compose.yml` have not been run against real infrastructure.
- The Upstox and Angel One adapters are tested only against hand-written fixtures, not live accounts.
- The Gemini fallback is tested only against mocked responses. Tool calling and key handling have not been run against the live Gemini API.
- LLM answer quality (citation validity, faithfulness, injection resistance) has not been measured; it needs a recorded run with a key. Retrieval metrics come from a small synthetic corpus and show regressions, not production quality.
- The NSE filings feeds are public RSS, but their terms for redistribution in a commercial product are unconfirmed.
- Analyst targets, earnings dates and news have no licensed source. In production those features report "unavailable". Reported results come from Upstox when a token is set; check its terms before showing them to other people.
- The legal documents are drafts.

## Layout

```
backend/   FastAPI app (main.py assembles; endpoints in routers/ and feature packages)
  agents_v2/  rag/  backtesting/  observability/  db/  migrations/  data/  evals/  tests/
frontend/  React app (src/), unit tests (vitest), end-to-end tests (e2e/)
deploy/    Cloud Run notes
docs/      architecture, backtesting limits
```

A project by Akash Bhuyan and Rushikesh Kedar.
